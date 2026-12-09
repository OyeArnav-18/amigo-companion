import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import copy,json,random,unittest
from unittest.mock import patch
from test_practice import Fixture
from app.domain import AmigoServiceError
from app.semantic_quiz import (VERSION,fingerprint,evidence_packet,clean_drafts,blind_review_packet,
    accepted_reviews,prepare_questions,cached_questions,save_session)
from app.practice_ui import PracticeGenerationWorker,PracticeSetupDialog

DRAFT={'concept':'Change','question':'What does a derivative measure at a point?',
       'options':{'A':'The local rate of change','B':'The total area over an interval','C':'The mean value over an interval','D':'The position of the vertical axis'},
       'correct_option':'A','evidence_id':'E0','explanation':'A derivative describes the local rate of change.'}


def solve_reviews(schema,system,user,answer='The local rate of change'):
    if 'verdicts' in schema['properties']:
        choices=json.loads(user)['choices']
        return {'verdicts':{text:'correct' if text==answer else 'incorrect' for text in choices},'clear':True,'options_fit':True,'reason':'Supported.'}
    items=json.loads(user.split('ITEMS:\n',1)[1])
    return {'reviews':[{'id':item['id'],'choices':{k:'correct' if v==answer else 'incorrect' for k,v in item['options'].items()},
                        'clear':True,'plausible_choices':True,'reason':'Supported by the excerpt.'} for item in items]}


class SemanticQuizTests(Fixture,unittest.TestCase):
    def evidence(self):return evidence_packet(self.source)
    def accepted(self):
        evidence=self.evidence();items,keys,mapping,schema=blind_review_packet([DRAFT],evidence,random.Random(3))
        response={'reviews':[{'id':'Q0','choices':{k:'correct' if k==keys['Q0'] else 'incorrect' for k in 'ABCD'},'clear':True,'plausible_choices':True,'reason':'Supported.'}]}
        return accepted_reviews(response,keys,mapping,evidence,self.source)[0]
    def test_stable_label_accepts_paraphrase_without_exact_text_match(self):
        valid,issues=clean_drafts({'questions':[DRAFT]},self.evidence())
        self.assertEqual([],issues);self.assertEqual(1,len(valid))
        self.assertNotIn(DRAFT['options']['A'],self.evidence()[0]['text'])
        self.assertEqual(0,self.accepted()[0]['answer_index'])
    def test_feedback_uses_exact_evidence_instead_of_unreviewed_model_explanation(self):
        evidence=self.evidence();draft=copy.deepcopy(DRAFT);draft['explanation']='The derivative is 999, an invented claim.'
        _,keys,mapping,_=blind_review_packet([draft],evidence)
        row={'id':'Q0','choices':{k:'correct' if k==keys['Q0'] else 'incorrect' for k in 'ABCD'},'clear':True,'plausible_choices':True}
        approved=accepted_reviews({'reviews':[row]},keys,mapping,evidence,self.source)[0]
        self.assertNotIn('999',approved[0]['explanation']);self.assertIn(evidence[0]['text'],approved[0]['explanation'])
    def test_reviewer_does_not_see_the_proposed_key_or_explanation(self):
        items,keys,mapping,schema=blind_review_packet([DRAFT],self.evidence(),random.Random(3))
        self.assertNotIn('correct_option',str(items));self.assertNotIn('explanation',str(items))
        self.assertNotEqual('A',keys['Q0']);self.assertEqual(1,schema['properties']['reviews']['minItems'])
    def test_overlapping_or_duplicate_options_and_broken_grammar_are_rejected(self):
        for change in ({'options':dict(DRAFT['options'],B=DRAFT['options']['A']+'!')},
                       {'question':'What is whether the system, according to your notes?'},
                       {'options':dict(DRAFT['options'],B='None of the above')},
                       {'correct_option':None}):
            raw=copy.deepcopy(DRAFT);raw.update(change)
            self.assertEqual([],clean_drafts({'questions':[raw]},self.evidence())[0])
    def test_code_operators_and_syntax_are_not_collapsed_into_duplicate_choices(self):
        for values in [ ['p->rollno','p.rollno','p[rollno]','p::rollno'], ['+','-','*','/'],
                        ['typedef int MyInt;','define int MyInt;','type def int MyInt;','alias int MyInt;'] ]:
            draft=copy.deepcopy(DRAFT);draft['options']=dict(zip('ABCD',values))
            valid,issues=clean_drafts({'questions':[draft]},self.evidence())
            self.assertEqual([],issues);self.assertEqual(1,len(valid))
    def test_ambiguous_unsupported_disagreeing_or_missing_review_never_saved(self):
        evidence=self.evidence();items,keys,mapping,schema=blind_review_packet([DRAFT],evidence)
        for answer in ['AMBIGUOUS','UNSUPPORTED',next(k for k in 'ABCD' if k!=keys['Q0'])]:
            payload={'reviews':[{'id':'Q0','choices':{k:'correct' if k==answer else 'unclear' if answer=='UNSUPPORTED' else 'incorrect' for k in 'ABCD'},'clear':True,'plausible_choices':True}]}
            self.assertEqual([],accepted_reviews(payload,keys,mapping,evidence,self.source)[0])
        self.assertEqual([],accepted_reviews({'reviews':[]},keys,mapping,evidence,self.source)[0])
        choices={k:'correct' if k in [keys['Q0'],next(k for k in 'ABCD' if k!=keys['Q0'])] else 'incorrect' for k in 'ABCD'}
        self.assertEqual([],accepted_reviews({'reviews':[{'id':'Q0','choices':choices,'clear':True,'plausible_choices':True}]},keys,mapping,evidence,self.source)[0])
        self.assertEqual([],cached_questions(self.service,self.source))
    def test_partial_review_keeps_valid_item_and_repairs_only_missing_questions(self):
        calls=[]
        def request(schema,system,user):
            calls.append((system,user))
            if 'questions' in schema['properties']:
                return {'questions':[copy.deepcopy(DRAFT)]} if len(calls)==1 else {'questions':[]}
            return solve_reviews(schema,system,user)
        questions=prepare_questions(self.source,request)
        self.assertEqual(1,len(questions));self.assertEqual(3,len(calls))
        self.assertIn('Avoid these accepted concepts',calls[-1][1])
    def test_duplicate_or_missing_reviews_cannot_approve_question(self):
        evidence=self.evidence();_,keys,mapping,_=blind_review_packet([DRAFT],evidence)
        row={'id':'Q0','choices':{k:'correct' if k==keys['Q0'] else 'incorrect' for k in 'ABCD'},'clear':True,'plausible_choices':True}
        self.assertEqual([],accepted_reviews({'reviews':[row,row]},keys,mapping,evidence,self.source)[0])
    def test_only_reviewed_questions_reused_after_restart_and_source_edit_invalidates(self):
        accepted=self.accepted();save_session(self.service,self.source,accepted)
        from app.practice import PracticeService
        from app.storage import SqliteDatabase
        reopened=PracticeService(SqliteDatabase(self.db.path,copy_legacy=False),self.knowledge)
        self.assertEqual(1,len(cached_questions(reopened,self.source)))
        changed=copy.deepcopy(self.source);changed['chunks'][0]['body']+=' New information.'
        self.assertNotEqual(fingerprint(self.source),fingerprint(changed));self.assertEqual([],cached_questions(reopened,changed))
        changed=copy.deepcopy(self.source);changed['id']='different-source'
        self.assertEqual([],cached_questions(reopened,changed))
        self.service.facts(self.source,1)
        self.assertEqual(VERSION,cached_questions(reopened,self.source)[0]['generator_version'])
    def test_session_checked_questions_can_be_reused_without_claiming_local_model_review(self):
        questions=self.accepted();questions[0]['review_method']='source-checked-session'
        save_session(self.service,self.source,questions)
        self.assertEqual('source-checked-session',cached_questions(self.service,self.source)[0]['review_method'])
    def test_option_shuffling_preserves_key_and_points_over_repeated_sessions(self):
        accepted=self.accepted()
        for seed in range(12):
            quiz=save_session(self.service,self.source,accepted,rng=random.Random(seed))
            q=quiz['questions'][0];self.assertEqual(DRAFT['options']['A'],q['options'][q['answer_index']])
            result=self.learning.record_attempt(quiz['id'],[q['answer_index']]);self.assertEqual(1,result['score'])
    def test_cancel_before_or_between_requests_does_not_save(self):
        calls=[]
        self.assertEqual([],prepare_questions(self.source,lambda *args:calls.append(args),lambda:True))
        self.assertEqual([],calls)
        def request(*args):calls.append(args);return {'questions':[DRAFT]}
        self.assertEqual([],prepare_questions(self.source,request,lambda:bool(calls)))
        self.assertEqual([],cached_questions(self.service,self.source))
    def test_all_rejections_fail_without_creating_empty_cache(self):
        with self.assertRaises(AmigoServiceError):prepare_questions(self.source,lambda *args:{'questions':[]})
        with self.db.connection() as c:self.assertEqual(0,c.execute('SELECT COUNT(*) FROM learning_quizzes').fetchone()[0])
    def test_worker_saves_only_reviewed_result_and_emits_stage_updates(self):
        worker=PracticeGenerationWorker(self.service,self.source);created=[];errors=[];stages=[]
        worker.created.connect(created.append);worker.failed.connect(errors.append);worker.status_changed.connect(stages.append)
        def request(schema,system,user):
            if 'questions' in schema['properties']:return {'questions':[copy.deepcopy(DRAFT)]}
            return solve_reviews(schema,system,user)
        with patch.object(type(worker.client),'__call__',side_effect=request):worker.run()
        self.assertEqual([],errors);self.assertEqual(1,len(created));self.assertTrue(stages)
        self.assertEqual('source_reviewed',created[0]['questions'][0]['practice_kind'])
        question=created[0]['questions'][0]
        self.assertEqual(DRAFT['options']['A'],question['options'][question['answer_index']])


class SemanticQuizUiTests(Fixture,unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])
    def test_old_sentence_generators_are_absent_and_cached_mode_is_source_bound(self):
        dialog=PracticeSetupDialog(self.service,self.topic,('note',self.note['id']))
        modes=[dialog.mode_combo.itemData(i) for i in range(dialog.mode_combo.count())]
        self.assertNotIn('facts',modes);self.assertNotIn('recall',modes);self.assertEqual('concept',dialog.mode_combo.currentData())
        dialog.deleteLater();self.app.processEvents()
    def test_title_does_not_expand_question_window(self):
        from app.assessment_ui import QuizTakeDialog
        quiz=self.service.recall(self.source,1);quiz['title']='Very long document title '*20
        dialog=QuizTakeDialog(quiz);dialog.resize(580,570);dialog.show();self.app.processEvents()
        self.assertEqual(40,dialog.source_title.height());self.assertIn('Very long',dialog.source_title.toolTip())
        self.assertEqual(0,dialog.question_scroll.horizontalScrollBar().maximum())
        dialog.close();dialog.deleteLater();self.app.processEvents()


class PracticeTransportTests(unittest.TestCase):
    def test_quiz_uses_selected_practice_model_with_short_memory_retention(self):
        from unittest.mock import Mock
        from app.quiz_client import OllamaQuizClient
        response=Mock();response.__enter__=Mock(return_value=response);response.__exit__=Mock(return_value=False)
        response.iter_lines.return_value=[json.dumps({'done':True,'done_reason':'stop','message':{'content':'{"reviews": []}'}}).encode()]
        with patch('app.quiz_client.OLLAMA_PRACTICE_MODEL','quiz-model'),patch('app.quiz_client.requests.post',return_value=response) as post:
            result=OllamaQuizClient()({'type':'object'},'Review','Question')
        self.assertEqual({'reviews':[]},result)
        payload=post.call_args.kwargs['json'];self.assertEqual('quiz-model',payload['model']);self.assertEqual('2m',payload['keep_alive'])
