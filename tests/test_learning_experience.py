import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import copy,json,unittest,uuid
from unittest.mock import patch
from test_practice import Fixture,TEXT
from app.agent import DesktopAgent
from app.learning_memory import LearningMemory
from app.study_cards import StudyCardsService,source_key
from app.source_context import source_profile,question_units
from app.services import ActivityService
from app.storage import SqliteDatabase,DOMAIN_MIGRATIONS
from app.assessment_ui import VivaPracticeDialog
from app.practice_ui import PracticeSetupDialog
from PySide6.QtWidgets import QApplication


def card_payload(count=6):
    prompts=['What does a derivative describe?', 'What does an integral measure?',
             'How would you explain local rate of change?', 'How is a tangent related to local approximation?',
             'What derivative does a constant have?', 'What does continuity tell you about jumps?']
    return {'questions':[{'question':q,'evidence_id':'E0','anchor':'A derivative describes rate of change'} for q in prompts[:count]]}


class QuestionBoundaryTests(unittest.TestCase):
    def test_rejects_continuation_from_dsa_comparison_and_following_code(self):
        body='compare to union.\nfloat z; }s;\n4. All members of union shares the memory space.\nBit Fields:\nThere are two ways to manipulate bits.\nstruct switch { unsigned on:1; };\n'+('long source paragraph. '*200)
        profile=source_profile([{'body':body,'reference':'DSA p. 15'}])
        self.assertEqual([],profile['questions']);self.assertEqual('study_notes',profile['kind'])
    def test_oversized_pseudo_question_is_discarded_instead_of_clipped(self):
        text='Compare the two approaches.\n'+('unrelated explanation '*300)
        self.assertEqual([],question_units([{'body':text,'reference':'p. 1'}]))
    def test_real_question_preserves_code_lines_and_stops_at_a_new_section(self):
        text='Q1. Explain the output of this code:\nint n = 2;\nprintf("%d", n);\nSyntax:\nUnrelated explanation.'
        questions=question_units([{'body':text,'reference':'p. 1'}])
        self.assertEqual(1,len(questions));self.assertIn('\nint n = 2;',questions[0]['question']);self.assertNotIn('Unrelated',str(questions))
        table=question_units([{'body':'Q1. Determine a safe sequence for these processes.\n\nProcess Allocation Maximum\nP0 1 2\nP1 2 3\nAssume one resource remains available.','reference':'p. 2'}])
        self.assertIn('Process Allocation Maximum',table[0]['question']);self.assertIn('one resource remains available',table[0]['question'])


class PersonalLearningMemoryTests(Fixture,unittest.TestCase):
    def test_saved_os_and_dsa_notes_are_known_without_calling_a_model(self):
        self.knowledge.save_note('Operating Systems Lab notes','OS','A process has its own address space.')
        self.knowledge.save_note('DSA structures and unions','DSA','A structure contains related fields.')
        agent=DesktopAgent(knowledge_service=self.knowledge);agent.document_context_id='attached-document'
        with patch.object(agent,'_answer_document_notes',side_effect=AssertionError('Global summary must not be trapped in one PDF')),patch.object(agent,'_ollama_chat',side_effect=AssertionError('Summary must use saved records')):
            answer=agent.respond('what are my learnings so far',[])
        self.assertIn('Operating Systems Lab notes',answer);self.assertIn('DSA structures',answer)
        self.assertIn('No study sessions have been logged',answer);self.assertNotIn('need a bit more context',answer)
    def test_context_refreshes_after_new_saved_work_and_restart(self):
        agent=DesktopAgent(knowledge_service=self.knowledge)
        before=agent.respond('what have I learned so far?',[])
        self.assertNotIn('Pointer revision',before)
        ActivityService(self.db).log_activity('Pointer revision',duration_minutes=25,topic_names=['DSA'])
        agent.reset_conversation()
        after=agent.respond('what have I studied so far?',[])
        self.assertIn('Pointer revision',after);self.assertIn('DSA',after)
        reopened=LearningMemory(SqliteDatabase(self.db.path,copy_legacy=False)).answer()
        self.assertIn('Pointer revision',reopened)
    def test_past_calendar_date_does_not_claim_event_attendance(self):
        with self.db.connection() as db:
            db.execute("INSERT INTO calendar_events(id,title,starts_at,ends_at,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",(str(uuid.uuid4()),'OS viva','2024-01-01T10:00:00','2024-01-01T11:00:00','scheduled','2024-01-01','2024-01-01'))
        answer=LearningMemory(self.db).answer()
        self.assertIn('OS viva',answer);self.assertIn('attendance not recorded',answer)
    def test_generic_chat_gets_saved_material_and_assessment_context(self):
        self.knowledge.save_note('Operating Systems notes','OS','Processes can share resources.')
        agent=DesktopAgent(knowledge_service=self.knowledge)
        with patch.object(agent,'_ollama_chat',return_value={'message':{'content':'Revise the recorded topics.'}}) as chat:
            agent._respond_local('Help me plan revision.',[],use_tools=False)
        messages=chat.call_args.args[0]
        self.assertIn('learning_records',messages[0]['content']);self.assertIn('OS',messages[0]['content'])
        self.assertIn('not proof',messages[0]['content'])
    def test_summary_reads_do_not_create_activity_evidence_or_change_states(self):
        with self.db.connection() as db:before=[db.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in ('activities','learning_evidence','topic_learning_state')]
        memory=LearningMemory(self.db);memory.answer();memory.context()
        with self.db.connection() as db:after=[db.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in ('activities','learning_evidence','topic_learning_state')]
        self.assertEqual(before,after)


class FastStudySessionTests(Fixture,unittest.TestCase):
    def test_six_questions_use_one_request_and_prepare_no_progress_records(self):
        calls=[]
        def request(schema,system,user):calls.append(schema);return card_payload()
        session=StudyCardsService(self.db).prepare(self.source,request)
        self.assertEqual(1,len(calls));self.assertEqual(6,len(session['questions']));self.assertEqual('guided',session['practice_mode'])
        with self.db.connection() as db:
            self.assertEqual(1,db.execute('SELECT COUNT(*) FROM study_card_sets').fetchone()[0])
            for table in ('learning_evidence','learning_quiz_attempts','viva_practice_attempts'):self.assertEqual(0,db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0])
    def test_prepared_session_reopens_without_a_model_and_invalidates_on_edit(self):
        service=StudyCardsService(self.db);service.prepare(self.source,lambda *args:card_payload())
        reopened=StudyCardsService(SqliteDatabase(self.db.path,copy_legacy=False))
        self.assertEqual(6,len(reopened.cached(self.source)['questions']))
        changed=copy.deepcopy(self.source);changed['chunks'][0]['body']+=' Additional content.'
        self.assertNotEqual(source_key(self.source),source_key(changed));self.assertIsNone(reopened.cached(changed))
        changed=copy.deepcopy(self.source);changed['id']='another-note';self.assertIsNone(reopened.cached(changed))
    def test_unsupported_duplicate_and_fragment_cards_are_removed_locally(self):
        payload=card_payload();payload['questions'][1]['anchor']='This phrase was never written.'
        payload['questions'][2]['question']=payload['questions'][0]['question']
        payload['questions'][3]['question']='What is whether the system?'
        session=StudyCardsService(self.db).prepare(self.source,lambda *args:payload)
        self.assertEqual(3,len(session['questions']))
        paper=copy.deepcopy(self.source);paper['profile']['kind']='question_sheet'
        with patch('app.quiz_client.requests.post',side_effect=AssertionError('No answer generation for an unsolved paper')):
            with self.assertRaises(Exception):StudyCardsService(self.db).prepare(paper,lambda *args:card_payload())
    def test_cancel_during_generation_does_not_save_prepared_bank(self):
        stopped=[]
        def request(*args):stopped.append(True);return card_payload()
        session=StudyCardsService(self.db).prepare(self.source,request,cancelled=lambda:bool(stopped))
        self.assertIsNone(session)
        with self.db.connection() as db:self.assertEqual(0,db.execute('SELECT COUNT(*) FROM study_card_sets').fetchone()[0])
    def test_self_review_persists_and_chat_recalls_it_without_an_automatic_score(self):
        session=StudyCardsService(self.db).prepare(self.source,lambda *args:card_payload())
        self.service.save_viva(session,[{'answer':'My answer','rating':'needs_practice'} for _ in session['questions']])
        answer=LearningMemory(self.db).answer()
        self.assertIn('Guided study self-review',answer)
        with self.db.connection() as db:self.assertEqual(0,db.execute('SELECT COUNT(*) FROM learning_quiz_attempts').fetchone()[0])
    def test_schema_eleven_upgrade_preserves_existing_learning_and_chat(self):
        path=self.root/'schema11.sqlite3'
        with patch.dict(DOMAIN_MIGRATIONS,{k:v for k,v in DOMAIN_MIGRATIONS.items() if k<=11},clear=True):
            old=SqliteDatabase(path,copy_legacy=False)
            from app.storage import ConversationStore
            ConversationStore(path).add_message('user','Keep my OS and DSA work')
        upgraded=SqliteDatabase(path,copy_legacy=False)
        with upgraded.connection() as db:
            self.assertEqual(12,db.execute('PRAGMA user_version').fetchone()[0]);self.assertEqual('Keep my OS and DSA work',db.execute('SELECT content FROM messages').fetchone()[0])


class FastPracticeUiTests(Fixture,unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_default_recommends_short_answer_and_labels_reuse_honestly(self):
        setup=PracticeSetupDialog(self.service,self.topic,('note',self.note['id']))
        self.assertEqual('guided',setup.mode_combo.currentData());self.assertEqual(6,setup.count_combo.currentData())
        self.assertNotIn('instant',' '.join(setup.mode_combo.itemText(i) for i in range(setup.mode_combo.count())).lower())
        setup.deleteLater();self.app.processEvents()
    def test_question_reader_preserves_lines_and_leaves_navigation_visible(self):
        session=StudyCardsService(self.db).prepare(self.source,lambda *args:card_payload())
        session['title']='Long source title '*20;session['questions'][0]['question']='Explain the following code:\nint value = 2;\nprintf("%d", value);'
        dialog=VivaPracticeDialog(session);dialog.resize(640,620);dialog.show();self.app.processEvents()
        self.assertLessEqual(dialog.question_label.height(),230);self.assertIn('\nint value',dialog.question_label.toPlainText())
        self.assertEqual(40,dialog.source_title.height());self.assertLess(dialog.next_button.mapTo(dialog,dialog.next_button.rect().bottomRight()).y(),dialog.height())
        dialog.reveal_button.click();dialog.rating_buttons['can_explain'].click();self.assertTrue(dialog.next_button.isEnabled())
        dialog.close();dialog.deleteLater();self.app.processEvents()
