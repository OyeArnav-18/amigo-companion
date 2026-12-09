import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from PySide6.QtWidgets import QApplication,QDialog
from app.assessment_ui import QuizTakeDialog,VivaPracticeDialog
from app.document_notes import DocumentNotesService
from app.features import LearningService
from app.knowledge import KnowledgeService
from app.practice import PracticeService
from app.practice_ui import EvidenceBrowser,PracticeSetupDialog,PracticeGenerationWorker,EvidenceHistoryDialog
from app.services import KnowledgeLinkService,GoalService
from app.storage import SqliteDatabase,DOMAIN_MIGRATIONS,ConversationStore

TEXT=('A derivative describes rate of change. The derivative of x squared is two x. '
      'A constant has derivative zero at every input value. An integral measures accumulated change over an interval. '
      'A tangent line is a local linear approximation. Continuous functions have no sudden jumps in their values.')
QUESTIONS=[
    {'question':'What does a derivative describe?','options':['rate of change','a folder','a circle','a keyboard'],'answer_text':'rate of change','explanation':'rate of change is described by a derivative.','support_quote':'A derivative describes rate of change.','source_index':1},
    {'question':'What is the derivative of x squared?','options':['two x','a circle','a file','a folder'],'answer_text':'two x','explanation':'two x is the derivative in the source.','support_quote':'The derivative of x squared is two x.','source_index':1},
    {'question':'What derivative does a constant have?','options':['a folder','zero','a circle','a keyboard'],'answer_text':'zero','explanation':'zero is the derivative of a constant.','support_quote':'A constant has derivative zero at every input value.','source_index':1}]


class Fixture:
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.db=SqliteDatabase(self.root/'practice.sqlite3',copy_legacy=False)
        self.materials=self.root/'materials';self.materials.mkdir()
        self.knowledge=KnowledgeService(self.db,knowledge_root=self.root/'notes',materials_root=self.materials)
        self.service=PracticeService(self.db,self.knowledge);self.learning=LearningService(self.db)
        self.note=self.knowledge.save_note('Generated calculus takeaway','Calculus',TEXT)
        self.topic=self.note['topic_id'];self.source=self.service.source('note',self.note['id'])
        self.patcher=patch('app.services.WORKSPACE_DIR',self.materials);self.patcher.start()
    def tearDown(self):self.patcher.stop();self.temp.cleanup()


class PracticeServiceTests(Fixture,unittest.TestCase):
    def test_selected_note_quiz_is_grounded_and_records_real_points_without_mastery_change(self):
        other=self.knowledge.save_note('Unrelated note','Calculus','SECRETZEBRA is a private code for another task.')
        quiz=self.service.recall(self.source,5)
        self.assertEqual(5,len(quiz['questions']));self.assertNotIn('SECRETZEBRA',str(quiz))
        for question in quiz['questions']:
            self.assertIn(question['options'][question['answer_index']],question['support_quote'])
            self.assertIn(question['support_quote'],TEXT)
        self.learning.set_state(self.topic,'understood')
        answers=[(q['answer_index']+1)%len(q['options']) for q in quiz['questions']]
        result=self.learning.record_attempt(quiz['id'],answers)
        self.assertEqual(0,result['score']);self.assertEqual(5,result['total'])
        topic=next(row for row in self.learning.topics() if row['id']==self.topic)
        self.assertEqual('understood',topic['learning_state'])
        self.assertIn('Source recall',self.learning.evidence(self.topic)[0]['summary'])

    def test_instant_mcq_derives_correct_keys_without_a_model(self):
        with patch('app.practice_ui.requests.post',side_effect=AssertionError('No model needed')):
            quiz=self.service.facts(self.source,5)
        self.assertEqual(5,len(quiz['questions']))
        self.assertTrue(all('___' not in item['question'] for item in quiz['questions']))
        self.assertTrue(all(item['options'][item['answer_index']] in item['support_quote'] for item in quiz['questions']))
        self.assertIn('What does a derivative describe?',str(quiz))
        result=self.learning.record_attempt(quiz['id'],[q['answer_index'] for q in quiz['questions']])
        self.assertEqual(5,result['score']);self.assertEqual(5,result['total'])

    def test_lab_tasks_do_not_get_invented_worked_answer_keys(self):
        note=self.knowledge.save_note('Lab tasks only','Lab','Write a C program to simulate the FCFS scheduling algorithm. Implement a shell script that checks if the input is a palindrome.')
        with self.assertRaises(Exception):self.service.facts(self.service.source('note',note['id']))

    def test_material_source_works_for_a_secondary_topic_and_excludes_other_materials(self):
        path=self.root/'source.txt';path.write_text(TEXT)
        material=KnowledgeLinkService(self.db).import_material(path,['First topic','Second topic']);self.knowledge.index_material(material.id)
        with self.db.connection() as connection:second=connection.execute("SELECT id FROM topics WHERE name='Second topic'").fetchone()[0]
        self.assertTrue(any(row['id']==material.id for row in self.service.choices(second)))
        source=self.service.source('topic',second)
        self.assertIn('rate of change',str(source['chunks']));self.assertEqual(second,source['topic_id'])

    def test_pdf_note_can_be_used_directly_as_a_practice_source(self):
        from test_document_notes import write_pdf
        doc=DocumentNotesService(self.db,self.knowledge).import_pdf(write_pdf(self.root/'notes.pdf',[TEXT]),topic_name='Calculus')
        source=self.service.source('document',doc['id'])
        self.assertEqual(doc['material_id'],source['id']);self.assertIn('p. 1',source['sources'][0])
        self.assertTrue(self.service.viva(source,3)['questions'])

    def test_viva_persists_answers_and_self_review_without_a_quiz_mark(self):
        session=self.service.viva(self.source,3)
        self.assertEqual(3,len(session['questions']))
        responses=[{'answer':'It describes local change.','rating':'can_explain'},
                   {'answer':'Need to revise this example.','rating':'needs_practice'}, {'answer':'','rating':'skipped'}]
        saved=self.service.save_viva(session,responses)
        reopened=SqliteDatabase(self.db.path,copy_legacy=False)
        with reopened.connection() as connection:
            row=connection.execute('SELECT * FROM viva_practice_attempts WHERE id=?',(saved['id'],)).fetchone()
            self.assertEqual(responses,json.loads(row['responses_json']))
            self.assertEqual(0,connection.execute('SELECT COUNT(*) FROM learning_quiz_attempts').fetchone()[0])
        evidence=self.learning.evidence(self.topic)[0]
        self.assertIsNone(evidence['score']);self.assertIn('Self-assessed',evidence['summary'])
        detail=self.service.evidence_detail(evidence)
        self.assertIn('Need to revise this example.',detail);self.assertIn('Knowledge/',detail)

    def test_unfinished_or_invalid_viva_cannot_create_evidence(self):
        session=self.service.viva(self.source,3)
        with self.assertRaises(Exception):self.service.save_viva(session,[])
        with self.assertRaises(Exception):self.service.save_viva(session,[{'rating':'correct'}]*3)
        self.assertEqual([],self.learning.evidence(self.topic))

    def test_task_only_viva_is_a_prompt_not_a_fabricated_worked_answer(self):
        note=self.knowledge.save_note('Lab task','OS','Write a C program to demonstrate a parent process communicating with its child.')
        session=self.service.viva(self.service.source('note',note['id']))
        self.assertIn('Write a C program',session['questions'][0]['question'])
        self.assertIn('does not supply a worked answer',session['questions'][0]['support_label'])

    def test_schema_ten_upgrade_retains_chat_and_notes(self):
        oldpath=self.root/'older.sqlite3'
        with patch.dict(DOMAIN_MIGRATIONS,{v:sql for v,sql in DOMAIN_MIGRATIONS.items() if v<=10},clear=True):
            old=SqliteDatabase(oldpath,copy_legacy=False);GoalService(old).create_goal('Preserve this goal')
            store=ConversationStore(oldpath);store.add_message('user','Preserve my notes chat')
        new=SqliteDatabase(oldpath,copy_legacy=False)
        with new.connection() as connection:
            self.assertEqual(11,connection.execute('PRAGMA user_version').fetchone()[0])
            self.assertEqual('Preserve my notes chat',connection.execute('SELECT content FROM messages').fetchone()[0])
            self.assertEqual('Preserve this goal',connection.execute('SELECT title FROM goals').fetchone()[0])


class PracticeWorkerTests(Fixture,unittest.TestCase):
    def response(self,questions):
        result=Mock();result.__enter__=Mock(return_value=result);result.__exit__=Mock(return_value=False)
        result.iter_lines.return_value=[json.dumps({'done':True,'done_reason':'stop','message':{'content':json.dumps({'questions':questions})}}).encode()]
        return result
    def test_model_answer_indices_are_derived_from_source_text_not_guessed_numbers(self):
        questions=copy.deepcopy(QUESTIONS)
        for item in questions:
            item['answer_index']=3
            item['explanation']='An invented explanation containing 999.'
        worker=PracticeGenerationWorker(self.service,self.source);created=[];errors=[];worker.created.connect(created.append);worker.failed.connect(errors.append)
        with patch('app.practice_ui.requests.post',return_value=self.response(questions)):worker.run()
        self.assertEqual([],errors);self.assertEqual([0,0,1],[q['answer_index'] for q in created[0]['questions']])
        self.assertNotIn('999',str(created[0]));self.assertIn('A derivative describes rate of change.',created[0]['questions'][0]['explanation'])
    def test_unsupported_model_answer_is_refused_without_saving(self):
        questions=copy.deepcopy(QUESTIONS);questions[0]['support_quote']='A derivative opens a folder.'
        worker=PracticeGenerationWorker(self.service,self.source);created=[];errors=[];worker.created.connect(created.append);worker.failed.connect(errors.append)
        with patch('app.practice_ui.requests.post',return_value=self.response(questions)):worker.run()
        self.assertEqual([],created);self.assertTrue(errors)
        with self.db.connection() as connection:self.assertEqual(0,connection.execute('SELECT COUNT(*) FROM learning_quizzes').fetchone()[0])
    def test_cancelled_generation_does_not_start_network_or_save(self):
        worker=PracticeGenerationWorker(self.service,self.source);worker.stop()
        with patch('app.practice_ui.requests.post') as request:worker.run()
        request.assert_not_called()


class PracticeUiTests(Fixture,unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_question_cards_lock_first_answer_and_show_correct_points(self):
        quiz=self.service.recall(self.source,3);dialog=QuizTakeDialog(quiz);dialog.show();self.app.processEvents()
        for i,question in enumerate(quiz['questions']):
            group=dialog._groups[i]
            selected=(question['answer_index']+1)%4 if i==0 else question['answer_index']
            group.button(selected).click();dialog.submit_button.click()
            self.assertTrue(dialog.feedback_label.isVisible());self.assertTrue(dialog.checked[i])
            group.button(question['answer_index']).click()
            self.assertEqual(selected,group.checkedId())
            dialog.submit_button.click()
        self.assertEqual(QDialog.DialogCode.Accepted,dialog.result())
        result=self.learning.record_attempt(quiz['id'],dialog.answers());self.assertEqual(2,result['score'])
        dialog.show_result(result);self.assertEqual(dialog.result_page,dialog.pages.currentWidget())
        labels=' '.join(item.text() for item in dialog.findChildren(__import__('PySide6.QtWidgets',fromlist=['QLabel']).QLabel))
        self.assertIn('2 / 3',labels);self.assertIn('67% correct',labels)
        dialog.close();dialog.deleteLater();self.app.processEvents()
    def test_long_answer_cards_wrap_without_horizontal_scrolling(self):
        quiz=self.service.recall(self.source,3)
        quiz['questions'][0]['options'][0]='Use an explicit sequence of steps to explain the relationship between these ideas. '*6
        dialog=QuizTakeDialog(quiz);dialog.resize(580,590);dialog.show();self.app.processEvents()
        self.assertEqual(0,dialog.question_scroll.horizontalScrollBar().maximum())
        button=dialog._groups[0].button(0);self.assertGreater(button.heightForWidth(350),48)
        self.assertLessEqual(dialog.submit_button.mapTo(dialog,dialog.submit_button.rect().bottomRight()).y(),dialog.height())
        dialog.close();dialog.deleteLater();self.app.processEvents()
    def test_viva_answer_reveal_self_review_and_skip(self):
        session=self.service.viva(self.source,3);dialog=VivaPracticeDialog(session)
        self.assertFalse(dialog.next_button.isEnabled());self.assertFalse(dialog.rating_buttons['can_explain'].isEnabled())
        dialog.response_edit.setPlainText('My own explanation');dialog.reveal_button.click();dialog.rating_buttons['can_explain'].click();dialog.next_button.click()
        dialog.skip_button.click();dialog.response_edit.setPlainText('Still revising');dialog.reveal_button.click();dialog.rating_buttons['needs_practice'].click();dialog.next_button.click()
        self.assertEqual(QDialog.DialogCode.Accepted,dialog.result())
        self.assertEqual(['can_explain','skipped','needs_practice'],[r['rating'] for r in dialog.responses()])
        self.assertEqual('My own explanation',dialog.responses()[0]['answer'])
        dialog.deleteLater();self.app.processEvents()
    def test_evidence_has_space_pagination_and_full_reflections(self):
        for i in range(55):self.learning.add_reflection(self.topic,f'Reflection {i}: '+('Useful detail. '*150)+'FULL ENDING')
        browser=EvidenceBrowser(self.db);browser.resize(650,500);browser.load(self.topic);browser.show();self.app.processEvents()
        self.assertEqual(50,len(browser.rows));browser.more.click();self.assertEqual(55,len(browser.rows))
        self.assertIn('FULL ENDING',browser.detail.toPlainText());self.assertEqual(0,browser.list.horizontalScrollBar().maximum())
        self.assertGreater(browser.list.height(),100);self.assertGreater(browser.detail.height(),120)
        browser.close();browser.deleteLater();self.app.processEvents()
    def test_learning_tabs_do_not_squeeze_evidence_between_controls(self):
        from app.learning_ui import LearningPanel
        panel=LearningPanel(self.db);panel.resize(800,660);panel.show();panel.detail_tabs.setCurrentIndex(1);self.app.processEvents()
        self.assertEqual(['Practice','Evidence','Next steps'],[panel.detail_tabs.tabText(i) for i in range(3)])
        self.assertGreaterEqual(panel.evidence_browser.height(),220)
        self.assertTrue(panel.full_evidence_button.isVisible());self.assertFalse(panel.quiz_button.isVisible())
        panel.close();panel.deleteLater();self.app.processEvents()
    def test_task_only_sources_default_to_original_questions(self):
        note=self.knowledge.save_note('Lab questions','Lab','Write a C program to simulate the FCFS scheduling algorithm.')
        dialog=PracticeSetupDialog(self.service,note['topic_id'],('note',note['id']))
        self.assertEqual('paper',dialog.mode_combo.currentData());self.assertTrue(dialog.task_source_hint)
        dialog.deleteLater();self.app.processEvents()

    def test_practice_page_scrolls_at_desktop_panel_height(self):
        from app.learning_ui import LearningPanel
        from PySide6.QtWidgets import QScrollArea
        panel=LearningPanel(self.db);panel.resize(640,450);panel.show();self.app.processEvents()
        scroll=panel.detail_tabs.widget(0)
        self.assertIsInstance(scroll,QScrollArea)
        self.assertEqual(0,scroll.horizontalScrollBar().maximum())
        self.assertGreater(scroll.verticalScrollBar().maximum(),0)
        panel.detail_tabs.setCurrentIndex(1);self.app.processEvents()
        self.assertTrue(panel.evidence_browser.compact);self.assertTrue(panel.evidence_browser.detail.isHidden())
        self.assertGreater(panel.evidence_list.height(),50)
        panel.close();panel.deleteLater();self.app.processEvents()

    def test_setup_preselects_exact_generated_note(self):
        dialog=PracticeSetupDialog(self.service,self.topic,('note',self.note['id']))
        self.assertEqual(('note',self.note['id']),dialog.source_combo.currentData())
        dialog.mode_combo.setCurrentIndex(dialog.mode_combo.findData('viva'));self.assertTrue(dialog.count_combo.isEnabled())
        dialog.mode_combo.setCurrentIndex(dialog.mode_combo.findData('concept'));self.assertFalse(dialog.count_combo.isEnabled())
        dialog.deleteLater();self.app.processEvents()
