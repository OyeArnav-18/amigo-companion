import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import copy,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from app.domain import AmigoServiceError
from app.learning_path_assessment import fact_questions,recall_questions
from app.source_context import source_profile,quiz_quality,statement_candidates
from app.reviewed_questions import topic_questions,BANK,REFERENCES
from app.practice import PracticeService
from app.practice_ui import PracticeSetupDialog,PracticeGenerationWorker
from app.storage import SqliteDatabase
from app.knowledge import KnowledgeService
from app.features import LearningService

PAPER='''Long Q
Apply the Banker's safety algorithm to several processes and resource types to decide
whether the system is in a safe state. Explain your sequence. (7m)
a) Describe how an operating system handles a page fault, including restarting the instruction.
b) Identify the necessary conditions for deadlock.
a) Compare FIFO, LRU and Optimal page replacement for the reference string
1, 2, 3, 1, 4 using three page frames.
b) Explain free-space management using bitmaps and counting.
a) Compare sequential, direct and indexed file access methods.
b) Discuss virtual memory and demand paging.
a) Apply FCFS and SSTF disk scheduling to requests 42, 110, 18.
Assume the head starts at 50 and initially moves toward larger cylinder numbers.
short q
1. a) Define swapping in an operating system.
b) Define a File Control Block (FCB).
'''

def chunks(text):return [{'body':text,'reference':'My Materials/exam.pdf, p. 1','source_path':'exam.pdf','source_locator':'p. 1'}]


class ContextClassificationTests(unittest.TestCase):
    def test_reproduces_whether_system_bug_and_refuses_fragment_quiz(self):
        profile=source_profile(chunks(PAPER))
        self.assertEqual('question_sheet',profile['kind']);self.assertGreaterEqual(len(profile['questions']),10)
        self.assertIn('banker',{topic['key'] for topic in profile['topics']})
        for builder in (fact_questions,recall_questions):
            with self.assertRaises(AmigoServiceError):builder(chunks(PAPER))
        self.assertEqual([],list(statement_candidates(chunks('Apply the safety algorithm to determine\nwhether the system is in a safe state.'))))

    def test_original_question_keeps_wrapped_clause_givens_and_initial_direction(self):
        units=source_profile(chunks(PAPER))['questions']
        first=units[0]['question'];self.assertTrue(first.startswith("Apply the Banker's"));self.assertIn('whether the system is in a safe state',first)
        disk=next(unit for unit in units if 'disk scheduling' in unit['question'])
        self.assertIn('42, 110, 18',disk['question']);self.assertIn('head starts at 50',disk['question']);self.assertIn('larger cylinder',disk['question'])
        replacement=next(unit for unit in units if 'FIFO' in unit['question'])
        self.assertIn('1, 2, 3, 1, 4',replacement['question']);self.assertIn('three page frames',replacement['question'])

    def test_header_and_numeric_markers_are_not_made_into_facts(self):
        text='Physics revision\nSet 1\nQ1. Explain conservation of momentum.\nQ2. Calculate the acceleration for the following masses.\nSet 2\nQ1. Compare two collision models.\nPage 1 of 2'
        profile=source_profile(chunks(text));self.assertEqual('question_sheet',profile['kind']);self.assertEqual(3,len(profile['questions']))
        self.assertEqual('Set 2',profile['questions'][-1]['section'])
        self.assertFalse(profile['topics'])
        self.assertNotIn('Page 1',str(profile['questions']))

    def test_unrelated_safe_state_swapping_or_indexing_do_not_inject_os_topics(self):
        for text in ['Explain how swapping two numbers works without a temporary variable.',
                     'Describe a safe state for a chemical reactor and its emergency valves.',
                     'Explain indexed access in a database query plan.']:
            self.assertEqual([],source_profile(chunks(text))['topics'])

    def test_worked_solutions_are_distinguished_from_unsolved_questions(self):
        text='Q1. Explain the effect of a constant on differentiation.\nAnswer:\nA constant has derivative zero at every input value.'
        profile=source_profile(chunks(text))
        self.assertEqual('worked_notes',profile['kind']);self.assertTrue(profile['has_solutions'])
        self.assertNotIn('has derivative zero',profile['questions'][0]['question'])
        self.assertIn('has derivative zero',profile['questions'][0]['solution'])

    def test_single_statement_does_not_get_three_fake_distractors(self):
        with self.assertRaises(AmigoServiceError):fact_questions(chunks('A constant has derivative zero at every input value.'))
        bad=[{'question':'What is whether the system, according to your notes?',
              'options':['in a safe state','This is not stated in the notes','The notes provide no definition','None of these descriptions is given']}]
        self.assertGreaterEqual(len(quiz_quality(bad)),2)

    def test_question_topic_mapping_has_no_file_or_disk_questions_for_bankers_only(self):
        profile=source_profile(chunks("Apply Banker's algorithm to determine whether the resource allocation is in a safe state."))
        questions=topic_questions(profile,8)
        self.assertTrue(questions);self.assertTrue(all(q['topic_key']=='banker' for q in questions))
        self.assertEqual([],quiz_quality(questions))
        self.assertTrue(all(q['reference_url'].startswith('https://') for q in questions))
        self.assertTrue(all(q['source_question'].startswith("Apply Banker's") for q in questions))

    def test_focus_and_breadth_are_enforced_and_prompts_are_not_repeated(self):
        profile=source_profile(chunks(PAPER))
        questions=topic_questions(profile,5,seed='test')
        self.assertEqual(5,len(questions));self.assertEqual(5,len({q['topic_key'] for q in questions}))
        self.assertEqual(5,len({q['question'] for q in questions}));self.assertEqual([],quiz_quality(questions))
        focused=topic_questions(profile,8,focus='replacement')
        self.assertTrue(all(q['topic_key']=='replacement' for q in focused))
        self.assertFalse(any('not stated' in option.lower() for q in questions for option in q['options']))

    def test_reviewed_numeric_answer_keys_are_computed_independently(self):
        need=next(entry for entry in BANK if entry[2].startswith('Maximum demand'))
        self.assertEqual(str([maximum-allocated for maximum,allocated in zip([7,5,3],[0,1,0])]),need[3][0])
        fcfs=next(entry for entry in BANK if entry[2].startswith('Under FCFS'))
        head=53;movement=0
        for request in [98,183,37]:movement+=abs(request-head);head=request
        self.assertEqual(str(movement)+' cylinders',fcfs[3][0])
        sequence=[1,2,3,1,4];fifo=[];lru=[];victims={}
        for page in sequence:
            if page not in fifo:
                if len(fifo)==3:victims['fifo']=fifo.pop(0)
                fifo.append(page)
            if page in lru:lru.remove(page)
            elif len(lru)==3:victims['lru']=lru.pop(0)
            lru.append(page)
        example=next(entry for entry in BANK if entry[2].startswith('With three initially'))
        self.assertEqual(f"FIFO: {victims['fifo']}; LRU: {victims['lru']}",example[3][0])


class ContextPracticeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.db=SqliteDatabase(self.root/'test.sqlite3',copy_legacy=False)
        self.knowledge=KnowledgeService(self.db,knowledge_root=self.root/'notes',materials_root=self.root/'materials')
        self.service=PracticeService(self.db,self.knowledge)
        self.note=self.knowledge.save_note('OS exam prompts','OS',PAPER);self.source=self.service.source('note',self.note['id'])
    def tearDown(self):self.temp.cleanup()
    def test_default_is_contextual_concepts_and_changing_source_recomputes_options(self):
        biology=self.knowledge.save_note('Biology exam prompts','OS','Explain the stages of mitosis. Define the role of a spindle.')
        dialog=PracticeSetupDialog(self.service,self.note['topic_id'],('note',self.note['id']))
        self.assertEqual('topics',dialog.mode_combo.currentData());self.assertGreater(dialog.focus_combo.count(),4)
        self.assertEqual(-1,dialog.mode_combo.findData('facts'));self.assertEqual(-1,dialog.mode_combo.findData('recall'))
        for index in range(dialog.source_combo.count()):
            if dialog.source_combo.itemData(index)==('note',biology['id']):dialog.source_combo.setCurrentIndex(index);break
        self.assertEqual('paper',dialog.mode_combo.currentData());self.assertEqual(1,dialog.focus_combo.count())
        self.assertEqual(-1,dialog.mode_combo.findData('topics'));dialog.deleteLater();self.app.processEvents()
    def test_complete_original_exam_practice_never_creates_a_guessed_grade(self):
        session=self.service.paper(self.source,5)
        self.assertEqual('paper',session['practice_mode']);self.assertTrue(session['questions'][0]['question'].startswith('Apply'))
        saved=self.service.save_viva(session,[{'answer':'My worked reasoning','rating':'needs_practice'} for _ in session['questions']])
        self.assertIn('Exam practice self-review',saved['summary'])
        with self.db.connection() as connection:
            self.assertEqual(0,connection.execute('SELECT COUNT(*) FROM learning_quiz_attempts').fetchone()[0])
            self.assertEqual(0,connection.execute('SELECT COUNT(*) FROM learning_quizzes').fetchone()[0])
    def test_all_original_prompts_can_be_practised_without_repeating_first_eight(self):
        session=self.service.paper(self.source,50)
        self.assertEqual(len(self.source['profile']['questions']),len(session['questions']))
        self.assertGreater(len(session['questions']),8)
        dialog=PracticeSetupDialog(self.service,self.note['topic_id'],('note',self.note['id']))
        dialog.mode_combo.setCurrentIndex(dialog.mode_combo.findData('paper'))
        self.assertGreaterEqual(dialog.count_combo.findData(50),0)
        dialog.deleteLater();self.app.processEvents()

    def test_topic_quiz_persists_why_each_question_was_selected(self):
        quiz=self.service.concepts(self.source,5,focus='banker')
        self.assertEqual('reviewed_topic',quiz['practice_kind']);self.assertTrue(2<=len(quiz['questions'])<=5)
        with self.db.connection() as connection:
            import json
            saved=json.loads(connection.execute('SELECT questions_json FROM learning_quizzes WHERE id=?',(quiz['id'],)).fetchone()[0])
        self.assertTrue(all(q['generator_version']=='context-practice-2' for q in saved))
        self.assertTrue(all(q['topic_key']=='banker' for q in saved));self.assertTrue(all(q['source_question'] for q in saved))
        self.assertTrue(all(q['reference_url'] for q in saved))
    def test_source_only_ai_cannot_invent_answers_for_question_sheet(self):
        worker=PracticeGenerationWorker(self.service,self.source);errors=[];worker.failed.connect(errors.append)
        with patch('app.quiz_client.requests.post') as network:worker.run()
        network.assert_not_called();self.assertTrue(errors)
    def test_viva_is_about_selected_topic_with_background_provenance(self):
        viva=self.service.viva(self.source,3,focus='banker')
        self.assertEqual(3,len(viva['questions']))
        self.assertTrue(all('Banker' in q['focus'] for q in viva['questions']))
        self.assertTrue(all('not a quoted solution' in q['support_label'] for q in viva['questions']))
