import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from datetime import date, timedelta
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication,QMessageBox
from app.storage import SqliteDatabase,DOMAIN_MIGRATIONS,ConversationStore
from app.services import KnowledgeLinkService,ProgressQuery,GoalService,ActivityService
from app.knowledge import KnowledgeService
from app.learning_path import LearningPathService
from app.learning_path_ui import LearningPathDialog,PathEditorDialog,PathAIWorker
from app.domain import AmigoServiceError
from app.agent import DesktopAgent

QUESTIONS=[{'question':'What does a derivative describe?','options':['Rate of change','A filename','A table','A folder'],
            'answer_index':0,'explanation':'The source defines derivative as rate of change.'} for _ in range(3)]


MODEL_QUESTIONS=[
    {'question':'What does a derivative describe?','options':['rate of change','a folder','a list','a sum'],'answer_text':'rate of change','explanation':'rate of change is what a derivative describes.','support_quote':'A derivative describes rate of change.','source_index':1},
    {'question':'What is the derivative of x squared?','options':['two x','zero','one','x cubed'],'answer_text':'two x','explanation':'two x follows from the supplied source.','support_quote':'The derivative of x squared is two x.','source_index':1},
    {'question':'What is the derivative of a constant?','options':['one','zero','two','x'],'answer_text':'zero','explanation':'zero is the derivative of a constant.','support_quote':'A constant has derivative zero.','source_index':1}]

class PathFixture:
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.materials=self.root/'materials';self.materials.mkdir()
        self.db=SqliteDatabase(self.root/'data.sqlite3',copy_legacy=False)
        self.knowledge=KnowledgeService(self.db,knowledge_root=self.root/'knowledge',materials_root=self.materials)
        self.service=LearningPathService(self.db,self.knowledge)
        self.patch=patch('app.services.WORKSPACE_DIR',self.materials);self.patch.start();self.addCleanup(self.patch.stop)
        self.goal=self.service.create_path('Learn calculus',['Derivatives','Integrals'],reason='Prepare for my exam')
        self.step=self.service.steps(self.goal)[0]['id']

    def attach(self,step=None,filename='source.txt',content='A derivative describes rate of change. The derivative of x squared is two x. A constant has derivative zero.'):
        step=step or self.step
        source=self.root/filename;source.write_text(content,encoding='utf-8')
        state=self.service.snapshot(step)
        material=KnowledgeLinkService(self.db).import_material(source,[state['topic']])
        self.knowledge.index_material(material.id);self.service.link_material(step,material.id)
        return source,material

    def prepare(self):
        source,material=self.attach()
        self.service.log_study(self.step,minutes=20,reflection='Worked through the power rule')
        note=self.service.save_note(self.step,'Derivative takeaway','A derivative measures the rate of change.',source_ids=[material.id])
        return source,material,note



class LearningPathTests(PathFixture,unittest.TestCase):
    def test_complete_learning_loop_survives_restart_without_invented_progress(self):
        self.assertEqual('source',self.service.snapshot(self.step)['next']['action'])
        task=self.service.plan_today(self.step)
        self.assertEqual(task['id'],self.service.plan_today(self.step)['id'])
        self.assertEqual(0,ProgressQuery(self.db).goal_progress(self.goal).activity_count)
        original,material=self.attach();original_bytes=original.read_bytes()
        self.assertEqual('study',self.service.snapshot(self.step)['next']['action'])
        self.service.log_study(self.step,minutes=15)
        self.assertEqual('note',self.service.snapshot(self.step)['next']['action'])
        note=self.service.save_note(self.step,'My explanation','Derivative means a rate of change.',source_ids=[material.id])
        self.assertEqual('assess',self.service.snapshot(self.step)['next']['action'])
        quiz=self.service.save_quiz(self.step,QUESTIONS,['source.txt'])
        self.service.record_attempt(self.step,quiz['id'],[1,1,1])
        self.assertEqual('review',self.service.snapshot(self.step)['next']['action'])
        self.service.record_attempt(self.step,quiz['id'],[0,0,0])
        self.assertEqual('complete',self.service.snapshot(self.step)['next']['action'])
        self.assertEqual(0,ProgressQuery(self.db).goal_progress(self.goal).milestone_completed)
        self.service.complete_step(self.step)
        progress=ProgressQuery(self.db).goal_progress(self.goal)
        self.assertEqual(1,progress.milestone_completed);self.assertEqual(1,progress.activity_count)
        reopened=LearningPathService(SqliteDatabase(self.db.path,copy_legacy=False),self.knowledge)
        self.assertEqual('Integrals',reopened.next_for_goal(self.goal)['topic'])
        self.assertEqual([material.id],reopened.snapshot(self.step)['note_sources'][note['id']])
        self.assertIn('rate of change',reopened.knowledge.read_note(note['id'])['content'])
        self.assertEqual(original_bytes,original.read_bytes())

    def test_followup_chooses_the_requested_goal_and_clears_pending_choice(self):
        self.service.create_path('Learn physics',['Motion'])
        agent=DesktopAgent(activity_service=ActivityService(self.db))
        with patch.object(agent,'_ollama_chat',side_effect=AssertionError('No model needed')):
            question=agent.respond('What should I study next?',[])
            self.assertIn('Which learning goal?',question)
            selected=agent._pending_learning_paths[1]
            answer=agent.respond('the second one',[])
            self.assertIn(self.service.next_for_goal(selected['id'])['topic'],answer)
            self.assertEqual([],agent._pending_learning_paths)
            self.assertIn('Motion',agent.respond('What should I study next for physics?',[]))

    def test_study_record_completes_existing_today_task_without_double_counting(self):
        from app.today import TodayService
        planned=self.service.plan_today(self.step)
        activity=self.service.log_study(self.step,minutes=25,reflection='Completed the examples')
        same=TodayService(self.db).complete_activity_item(planned['id'])
        self.assertEqual(activity['id'],same['id'])
        self.assertEqual(1,ProgressQuery(self.db).goal_progress(self.goal).activity_count)
        self.assertEqual(25,ActivityService(self.db).list_activities(goal_id=self.goal)[0]['duration_minutes'])

    def test_step_scoped_sources_and_attempts_do_not_leak_between_goals(self):
        self.prepare()
        other_goal=self.service.create_path('Another calculus goal',['Derivatives'])
        other_step=self.service.steps(other_goal)[0]['id']
        self.service.save_note(other_step,'Unrelated example','DO NOT USE THIS OTHER GOAL SECRET')
        source=self.service.quiz_source(self.step)
        self.assertNotIn('OTHER GOAL SECRET',str(source))
        quiz=self.service.save_quiz(self.step,QUESTIONS,['source.txt'])
        with self.assertRaises(AmigoServiceError):self.service.record_attempt(other_step,quiz['id'],[0,0,0])
        self.assertIsNone(self.service.snapshot(other_step)['attempt'])

    def test_completion_requires_study_note_and_passed_check(self):
        self.attach();quiz=self.service.save_quiz(self.step,QUESTIONS,['source.txt'])
        self.service.record_attempt(self.step,quiz['id'],[0,0,0])
        with self.assertRaises(AmigoServiceError):self.service.complete_step(self.step)
        self.service.log_study(self.step)
        with self.assertRaises(AmigoServiceError):self.service.complete_step(self.step)
        self.service.save_note(self.step,'Takeaway','I can explain the rate of change.')
        self.assertEqual('completed',self.service.complete_step(self.step)['milestone_status'])
        self.service.complete_step(self.step)
        self.assertEqual(1,ProgressQuery(self.db).goal_progress(self.goal).milestone_completed)

    def test_instant_source_recall_is_persistent_and_requires_user_readiness(self):
        self.prepare()
        quiz=self.service.quick_check(self.step)
        self.assertEqual('recall',quiz['check_kind'])
        self.assertTrue(1<=len(quiz['questions'])<=3)
        self.service.record_attempt(self.step,quiz['id'],[q['answer_index'] for q in quiz['questions']])
        with self.assertRaises(AmigoServiceError):self.service.complete_step(self.step)
        self.service.complete_step(self.step,ready_confirmed=True)
        reopened=LearningPathService(SqliteDatabase(self.db.path,copy_legacy=False),self.knowledge)
        self.assertEqual('recall',reopened.snapshot(self.step)['attempt']['check_kind'])
        self.assertEqual('completed',reopened.snapshot(self.step)['milestone_status'])

    def test_path_creation_is_atomic_and_rejects_duplicate_topics(self):
        before=len(GoalService(self.db).list_goals())
        with self.assertRaises(AmigoServiceError):self.service.create_path('Bad path',['Python','python'])
        with patch('app.learning_path.ActivityService._get_or_create_topic',side_effect=[str(self.service.snapshot(self.step)['topic_id']),RuntimeError('injected failure')]):
            with self.assertRaises(RuntimeError):self.service.create_path('Rollback goal',['One','Two'])
        self.assertEqual(before,len(GoalService(self.db).list_goals()))
        self.assertFalse(any(path['title']=='Rollback goal' for path in self.service.paths()))

    def test_finishing_all_topics_recommends_reviewing_the_overall_goal(self):
        for step in self.service.steps(self.goal):
            GoalService(self.db).complete_milestone(step['milestone_id'])
        result=self.service.next_for_goal(self.goal)
        self.assertEqual('goal',result['next']['action'])
        self.assertIn('All learning milestones are complete',result['next']['reason'])

    def test_assistant_next_step_reads_saved_records_without_model(self):
        agent=DesktopAgent(activity_service=ActivityService(self.db))
        with patch.object(agent,'_ollama_chat',side_effect=AssertionError('No model needed')):
            answer=agent.respond('What should I study next?',[])
        self.assertIn('Derivatives',answer);self.assertIn('Add your first source',answer)
        GoalService(self.db).change_status(self.goal,'paused')
        with self.assertRaises(AmigoServiceError):self.service.plan_today(self.step)

    def test_upgrade_from_version_eight_keeps_chat_and_goal(self):
        path=self.root/'old.sqlite3'
        old={version:sql for version,sql in DOMAIN_MIGRATIONS.items() if version<=8}
        with patch.dict(DOMAIN_MIGRATIONS,old,clear=True):
            old_db=SqliteDatabase(path,copy_legacy=False)
            goal=GoalService(old_db).create_goal('Preserved goal')
            store=ConversationStore(path);store.add_message('user','Preserve this conversation')
        new_db=SqliteDatabase(path,copy_legacy=False)
        self.assertEqual('Preserved goal',GoalService(new_db).get_goal(goal['id'])['title'])
        with new_db.connection() as connection:
            self.assertEqual(11,connection.execute('PRAGMA user_version').fetchone()[0])
            self.assertEqual('Preserve this conversation',connection.execute('SELECT content FROM messages').fetchone()[0])

class LearningPathUiTests(PathFixture,unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def test_guided_ui_can_save_and_reopen_a_takeaway_and_protect_unsaved_changes(self):
        self.attach()
        window=LearningPathDialog(self.db,service=self.service,goal_id=self.goal)
        window.show();self.app.processEvents()
        self.assertEqual(self.step,window.current_step)
        window.note_body.setPlainText('My own explanation of the derivative.')
        window.save_note()
        self.assertFalse(window._dirty)
        window.note_body.setPlainText('Unsaved change')
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Cancel):
            window.steps.setCurrentRow(1)
        self.assertEqual(self.step,window.current_step)
        self.assertEqual('Unsaved change',window.note_body.toPlainText())
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Discard):window.reject()
        window.deleteLater();self.app.processEvents()
        reopened=LearningPathDialog(self.db,service=self.service,goal_id=self.goal)
        self.assertEqual('My own explanation of the derivative.',reopened.note_body.toPlainText())
        reopened.reject();reopened.deleteLater();self.app.processEvents()

    def test_path_dialog_keeps_footer_reachable_on_a_small_display(self):
        window=LearningPathDialog(self.db,service=self.service,goal_id=self.goal)
        window.resize(760,600);window.show();self.app.processEvents()
        self.assertLessEqual(window.minimumSizeHint().height(),600)
        self.assertLessEqual(window.close_button.mapTo(window,window.close_button.rect().bottomRight()).y(),window.height())
        self.assertTrue(window.tabs.widget(0).widgetResizable())
        window.reject();window.deleteLater();self.app.processEvents()

    def test_ai_draft_is_not_saved_until_user_accepts_it(self):
        window=LearningPathDialog(self.db,service=self.service,goal_id=self.goal)
        window.draft_ready({'content':'Editable generated draft','material_ids':[]})
        self.assertEqual([],self.service.snapshot(self.step)['notes'])
        self.assertTrue(window._dirty)
        self.assertTrue(window.save_note())
        self.assertEqual(1,len(self.service.snapshot(self.step)['notes']))
        window.reject();window.deleteLater();self.app.processEvents()

    def test_starting_points_are_editable_and_creation_is_not_automatic(self):
        editor=PathEditorDialog()
        editor.preset.setCurrentIndex(2)
        self.assertIn('Linear algebra',editor.topics.toPlainText())
        self.assertEqual(1,len(self.service.paths()))
        editor.topics.setPlainText('My first topic\nMy second topic')
        self.assertEqual(['My first topic','My second topic'],editor.values()['topics'])
        editor.reject();editor.deleteLater();self.app.processEvents()

class PathModelWorkerTests(PathFixture,unittest.TestCase):
    def response(self,content,reason='stop'):
        import json
        class Response:
            def __enter__(self):return self
            def __exit__(self,*args):return False
            def raise_for_status(self):pass
            def close(self):pass
            def iter_lines(self):
                yield json.dumps({'message':{'content':content[:len(content)//2]},'done':False}).encode()
                yield json.dumps({'message':{'content':content[len(content)//2:]},'done':True,'done_reason':reason}).encode()
        return Response()

    def test_generated_quiz_uses_step_sources_and_persists_after_complete_response(self):
        import json
        self.attach()
        worker=PathAIWorker(self.service,self.step,'quiz');results=[];errors=[]
        worker.ready.connect(results.append);worker.failed.connect(errors.append)
        with patch('app.learning_path_ui.requests.post',return_value=self.response(json.dumps({'questions':MODEL_QUESTIONS}))) as post:
            worker.run()
        self.assertEqual([],errors);self.assertEqual(1,len(results))
        request=post.call_args.kwargs['json']
        self.assertTrue(request['stream'])
        self.assertEqual(3,request['format']['properties']['questions']['minItems'])
        self.assertIn('rate of change',request['messages'][1]['content'])
        self.assertTrue(self.service.snapshot(self.step)['quiz'])
        self.assertIsNone(self.service.snapshot(self.step)['attempt'])

    def test_cancelled_or_truncated_quiz_does_not_save_an_assessment(self):
        import json
        self.attach()
        for cancelled in (True,False):
            worker=PathAIWorker(self.service,self.step,'quiz');errors=[];worker.failed.connect(errors.append)
            if cancelled:worker.stop()
            with patch('app.learning_path_ui.requests.post',return_value=self.response(json.dumps({'questions':QUESTIONS}),'length')):
                worker.run()
            self.assertIsNone(self.service.snapshot(self.step)['quiz'])
            if not cancelled:self.assertTrue(errors)

    def test_no_sources_prevents_an_ai_request(self):
        worker=PathAIWorker(self.service,self.step,'note');errors=[];worker.failed.connect(errors.append)
        with patch('app.learning_path_ui.requests.post') as post:worker.run()
        post.assert_not_called();self.assertTrue(errors)
        self.assertEqual([],self.service.snapshot(self.step)['notes'])


class AssessmentGroundingTests(unittest.TestCase):
    def test_answer_index_is_derived_from_source_supported_answer_text(self):
        from app.learning_path_assessment import validate_questions
        chunks=[{'body':'A derivative describes rate of change. The derivative of x squared is two x. A constant has derivative zero.'}]
        validated=validate_questions({'questions':MODEL_QUESTIONS},chunks)
        self.assertEqual([0,0,1],[q['answer_index'] for q in validated])
        self.assertIn('Source [S1]',validated[0]['explanation'])

    def test_hallucinated_answers_quotes_and_numeric_contradictions_are_rejected(self):
        import copy
        from app.learning_path_assessment import validate_questions
        chunks=[{'body':'A derivative describes rate of change. The derivative of x squared is two x. A constant has derivative zero.'}]
        for field,value in [('answer_text','a folder'),('support_quote','This quote was not in the source.'),('explanation','999 is the answer.'),('source_index',4)]:
            questions=copy.deepcopy(MODEL_QUESTIONS);questions[0][field]=value
            with self.assertRaises(AmigoServiceError):validate_questions({'questions':questions},chunks)
