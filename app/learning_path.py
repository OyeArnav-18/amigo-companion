"""Connect existing goals, sources, notes, study records and assessments."""
from __future__ import annotations
from datetime import date
import json
from pathlib import Path
import uuid

from .domain import AmigoServiceError
from .features import LearningService
from .knowledge import KnowledgeService
from .services import ActivityService, GoalService
from .storage import SqliteDatabase, _now
from .today import TodayService

PASS_RATIO = .65


class LearningPathService:
    def __init__(self, database: SqliteDatabase, knowledge: KnowledgeService | None = None):
        self.db = database
        self.knowledge = knowledge or KnowledgeService(database)
        self.learning = LearningService(database)

    def create_path(self, title: str, topics: list[str], *, reason='', goal_id=None, target_date=None):
        title, reason = str(title).strip(), str(reason).strip()
        topics = [str(topic).strip() for topic in topics]
        if not title or len(title) > 200 or len(reason) > 4000:
            raise AmigoServiceError('Give the goal a name (up to 200 characters) and a short reason.')
        if not 1 <= len(topics) <= 12 or any(not topic or len(topic) > 120 for topic in topics):
            raise AmigoServiceError('Add 1–12 learning steps, each with a topic up to 120 characters.')
        if len({topic.casefold() for topic in topics}) != len(topics):
            raise AmigoServiceError('Use a different topic for each step.')
        if target_date:
            try: target_date = date.fromisoformat(str(target_date)).isoformat()
            except ValueError as exc: raise AmigoServiceError('Choose a valid target date.') from exc
            if target_date < date.today().isoformat(): raise AmigoServiceError('The goal target must be today or later.')
        timestamp = _now()
        with self.db.connection() as connection:
            if goal_id:
                goal = connection.execute('SELECT * FROM goals WHERE id=?',(goal_id,)).fetchone()
                if not goal or goal['status'] == 'completed': raise AmigoServiceError('Choose an active or paused goal.')
                if connection.execute('SELECT 1 FROM learning_paths WHERE goal_id=?',(goal_id,)).fetchone():
                    raise AmigoServiceError('This goal already has a learning path. Open it to continue.')
            else:
                if connection.execute('SELECT 1 FROM goals WHERE title=? COLLATE NOCASE',(title,)).fetchone():
                    raise AmigoServiceError('That goal already exists. Choose it from the goal list.')
                goal_id = str(uuid.uuid4())
                connection.execute('''INSERT INTO goals(id,title,description,start_date,target_date,priority,status,created_at,updated_at)
                    VALUES(?,?,?,?,?,2,'active',?,?)''',(goal_id,title,reason,date.today().isoformat(),target_date,timestamp,timestamp))
                connection.execute("INSERT INTO goal_events(goal_id,event_type,details,created_at) VALUES(?,'created',?,?)",(goal_id,title,timestamp))
            connection.execute('INSERT INTO learning_paths(goal_id,created_at) VALUES(?,?)',(goal_id,timestamp))
            for position, topic in enumerate(topics):
                topic_id = ActivityService._get_or_create_topic(connection,topic)
                connection.execute('INSERT OR IGNORE INTO goal_topics(goal_id,topic_id,created_at) VALUES(?,?,?)',(goal_id,topic_id,timestamp))
                milestone_id = str(uuid.uuid4())
                connection.execute('''INSERT INTO milestones(id,goal_id,title,status,created_at,updated_at)
                    VALUES(?,?,?,'pending',?,?)''',(milestone_id,goal_id,f'Study {topic} and check understanding',timestamp,timestamp))
                connection.execute('INSERT INTO learning_path_steps(id,goal_id,position,topic_id,milestone_id,created_at) VALUES(?,?,?,?,?,?)',
                                   (str(uuid.uuid4()),goal_id,position,topic_id,milestone_id,timestamp))
            connection.execute("INSERT INTO goal_events(goal_id,event_type,details,created_at) VALUES(?,'learning_path_created',?,?)",
                               (goal_id,f'{len(topics)} user-reviewed learning steps',timestamp))
        return goal_id

    def paths(self):
        with self.db.connection() as connection:
            return [dict(row) for row in connection.execute('''SELECT g.*,p.created_at AS path_created_at
                FROM learning_paths p JOIN goals g ON g.id=p.goal_id ORDER BY p.created_at DESC,g.title''')]

    def steps(self, goal_id):
        with self.db.connection() as connection:
            return [dict(row) for row in connection.execute('''SELECT s.*,t.name AS topic,m.title AS milestone_title,m.status AS milestone_status
                FROM learning_path_steps s JOIN topics t ON t.id=s.topic_id JOIN milestones m ON m.id=s.milestone_id
                WHERE s.goal_id=? ORDER BY s.position''',(goal_id,))]

    def _step(self, step_id):
        with self.db.connection() as connection:
            row = connection.execute('''SELECT s.*,t.name AS topic,g.status AS goal_status,m.status AS milestone_status
                FROM learning_path_steps s JOIN topics t ON t.id=s.topic_id JOIN goals g ON g.id=s.goal_id
                JOIN milestones m ON m.id=s.milestone_id WHERE s.id=?''',(step_id,)).fetchone()
        if not row: raise AmigoServiceError('That learning step no longer exists.')
        return dict(row)

    def link_material(self, step_id, material_id):
        step = self._step(step_id)
        with self.db.connection() as connection:
            if not connection.execute('SELECT 1 FROM material_topics WHERE material_id=? AND topic_id=?',(material_id,step['topic_id'])).fetchone():
                raise AmigoServiceError('Choose a material linked to this topic.')
            connection.execute('INSERT OR IGNORE INTO learning_path_materials(step_id,material_id) VALUES(?,?)',(step_id,material_id))

    def save_note(self, step_id, title, content, *, note_id=None, source_ids=()):
        step = self._step(step_id)
        if not str(content).strip(): raise AmigoServiceError('Write a takeaway before saving the note.')
        source_ids = list(dict.fromkeys(source_ids))
        with self.db.connection() as connection:
            if note_id and not connection.execute('SELECT 1 FROM learning_path_notes WHERE step_id=? AND note_id=?',(step_id,note_id)).fetchone():
                raise AmigoServiceError('This note belongs to a different step.')
            for material_id in source_ids:
                if not connection.execute('SELECT 1 FROM learning_path_materials WHERE step_id=? AND material_id=?',(step_id,material_id)).fetchone():
                    raise AmigoServiceError('A linked source does not belong to this step.')
        note = self.knowledge.save_note(title,step['topic'],content,note_id)
        with self.db.connection() as connection:
            connection.execute('INSERT OR IGNORE INTO learning_path_notes(step_id,note_id) VALUES(?,?)',(step_id,note['id']))
            connection.execute('DELETE FROM learning_path_note_sources WHERE note_id=?',(note['id'],))
            for material_id in source_ids:
                connection.execute('INSERT INTO learning_path_note_sources(note_id,material_id) VALUES(?,?)',(note['id'],material_id))
        return note

    def log_study(self, step_id, *, minutes=None, reflection=''):
        step = self._step(step_id)
        if step['goal_status'] != 'active': raise AmigoServiceError('Resume this goal before logging a new study session.')
        reflection = str(reflection).strip()
        if len(reflection)>4000: raise AmigoServiceError('Keep the session takeaway under 4,000 characters.')
        if minutes is not None:
            try: minutes = int(minutes)
            except (TypeError, ValueError) as exc: raise AmigoServiceError('Study minutes must be a whole number.') from exc
            if not 1 <= minutes <= 1440: raise AmigoServiceError('Study time must be between 1 and 1,440 minutes.')
        with self.db.connection() as connection:
            planned = connection.execute('''SELECT d.* FROM daily_activity_items d JOIN learning_path_tasks p ON p.item_id=d.id
                WHERE p.step_id=? AND d.activity_date=? AND d.status='pending' ORDER BY d.created_at LIMIT 1''',(step_id,date.today().isoformat())).fetchone()
        if planned:
            activity = TodayService(self.db).complete_activity_item(planned['id'])
            with self.db.connection() as connection:
                connection.execute('UPDATE activities SET duration_minutes=?, reflection=? WHERE id=?',(minutes,reflection,activity['id']))
                return dict(connection.execute('SELECT * FROM activities WHERE id=?',(activity['id'],)).fetchone())
        return ActivityService(self.db).log_activity(f'Studied {step["topic"]}',duration_minutes=minutes,
            reflection=reflection,goal_ids=[step['goal_id']],topic_names=[step['topic']])

    def plan_today(self, step_id):
        step = self._step(step_id)
        if step['goal_status'] != 'active': raise AmigoServiceError('Resume this goal before planning new work.')
        if step['milestone_status'] == 'completed': raise AmigoServiceError('This step is already complete.')
        with self.db.connection() as connection:
            row = connection.execute('''SELECT d.* FROM daily_activity_items d JOIN learning_path_tasks p ON p.item_id=d.id
                WHERE p.step_id=? AND d.activity_date=? ORDER BY d.created_at LIMIT 1''',(step_id,date.today().isoformat())).fetchone()
        if row: return dict(row)
        # An immediate transaction makes repeated clicks/concurrent requests idempotent.
        with self.db.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('''SELECT d.* FROM daily_activity_items d JOIN learning_path_tasks p ON p.item_id=d.id
                WHERE p.step_id=? AND d.activity_date=? LIMIT 1''',(step_id,date.today().isoformat())).fetchone()
            if row: return dict(row)
            item_id, timestamp = str(uuid.uuid4()), _now()
            connection.execute('''INSERT INTO daily_activity_items(id,activity_date,title,goal_id,topic_id,status,created_at,updated_at)
                VALUES(?,?,?,?,?,'pending',?,?)''',(item_id,date.today().isoformat(),f'Study {step["topic"]}',step['goal_id'],step['topic_id'],timestamp,timestamp))
            connection.execute('INSERT INTO learning_path_tasks(step_id,item_id) VALUES(?,?)',(step_id,item_id))
            return dict(connection.execute('SELECT * FROM daily_activity_items WHERE id=?',(item_id,)).fetchone())

    def quiz_source(self, step_id):
        step = self._step(step_id)
        with self.db.connection() as connection:
            chunks = connection.execute('''SELECT c.title,c.body,c.source_path,c.source_locator,c.note_id,c.material_id
                FROM knowledge_chunks c LEFT JOIN material_index_state i ON i.material_id=c.material_id
                WHERE (c.note_id IN (SELECT note_id FROM learning_path_notes WHERE step_id=?) OR
                  (c.material_id IN (SELECT material_id FROM learning_path_materials WHERE step_id=?) AND i.status='indexed'))
                ORDER BY CASE WHEN c.material_id IS NOT NULL THEN 0 ELSE 1 END,c.part_no LIMIT 6''',(step_id,step_id)).fetchall()
        return {'topic': {'id':step['topic_id'],'name':step['topic']},'chunks':[dict(row) for row in chunks]}

    def save_quiz(self, step_id, questions, sources, *, kind="concept"):
        step = self._step(step_id)
        if not self.quiz_source(step_id)['chunks']: raise AmigoServiceError('Add a readable material or note first.')
        if kind not in {'concept','recall'}: raise AmigoServiceError('Choose a supported check type.')
        quiz = self.learning.save_quiz(step['topic_id'],questions,sources)
        with self.db.connection() as connection:
            connection.execute('INSERT INTO learning_path_quizzes(step_id,quiz_id,kind) VALUES(?,?,?)',(step_id,quiz['id'],kind))
        return {**quiz,'check_kind':kind}

    def quick_check(self, step_id):
        from .learning_path_assessment import recall_questions
        source=self.quiz_source(step_id)
        questions=recall_questions(source['chunks'])
        sources=list(dict.fromkeys(f"{chunk['source_path']} {chunk['source_locator']}".strip() for chunk in source['chunks'][:4]))
        return self.save_quiz(step_id,questions,sources,kind='recall')

    def record_attempt(self, step_id, quiz_id, answers):
        with self.db.connection() as connection:
            if not connection.execute('SELECT 1 FROM learning_path_quizzes WHERE step_id=? AND quiz_id=?',(step_id,quiz_id)).fetchone():
                raise AmigoServiceError('That assessment belongs to a different learning step.')
        result = self.learning.record_attempt(quiz_id,answers)
        if result['ratio'] >= PASS_RATIO:
            step = self._step(step_id)
            with self.db.connection() as connection:
                state = connection.execute('SELECT state FROM topic_learning_state WHERE topic_id=?',(step['topic_id'],)).fetchone()
            if state and state['state'] == 'needs_revision':
                self.learning.set_state(step['topic_id'],'learning','Latest learning-path check improved; continue applying the topic. This is not evidence of mastery.')
        return result

    def snapshot(self, step_id):
        step = self._step(step_id)
        with self.db.connection() as connection:
            materials = [dict(row) for row in connection.execute('''SELECT m.*,i.status AS index_status,i.error_message
                FROM learning_path_materials p JOIN materials m ON m.id=p.material_id LEFT JOIN material_index_state i ON i.material_id=m.id
                WHERE p.step_id=? ORDER BY m.imported_at''',(step_id,))]
            notes = [dict(row) for row in connection.execute('''SELECT n.*,EXISTS(SELECT 1 FROM knowledge_chunks c WHERE c.note_id=n.id) AS has_content FROM learning_path_notes p JOIN knowledge_notes n ON n.id=p.note_id
                WHERE p.step_id=? ORDER BY n.updated_at DESC''',(step_id,))]
            studies = [dict(row) for row in connection.execute('''SELECT a.* FROM activities a
                JOIN activity_goals g ON g.activity_id=a.id JOIN activity_topics t ON t.activity_id=a.id
                WHERE g.goal_id=? AND t.topic_id=? ORDER BY a.occurred_at DESC''',(step['goal_id'],step['topic_id']))]
            last_quiz = connection.execute('''SELECT q.*,p.kind AS check_kind FROM learning_path_quizzes p JOIN learning_quizzes q ON q.id=p.quiz_id
                WHERE p.step_id=? ORDER BY q.created_at DESC,q.id DESC LIMIT 1''',(step_id,)).fetchone()
            attempt = connection.execute('''SELECT a.*,p.kind AS check_kind FROM learning_path_quizzes p JOIN learning_quiz_attempts a ON a.quiz_id=p.quiz_id
                WHERE p.step_id=? ORDER BY a.created_at DESC,a.id DESC LIMIT 1''',(step_id,)).fetchone()
            sources = {note['id']:[str(row[0]) for row in connection.execute('SELECT material_id FROM learning_path_note_sources WHERE note_id=?',(note['id'],))] for note in notes}
        result = {**step,'materials':materials,'notes':notes,'studies':studies,'note_sources':sources,
                  'quiz':dict(last_quiz) if last_quiz else None,'attempt':dict(attempt) if attempt else None}
        result['next'] = self._recommend(result)
        if step['milestone_status']=='completed' and step['goal_status']=='active':
            with self.db.connection() as connection:
                pending=connection.execute("SELECT COUNT(*) FROM learning_path_steps p JOIN milestones m ON m.id=p.milestone_id WHERE p.goal_id=? AND m.status!='completed'",(step['goal_id'],)).fetchone()[0]
            if pending==0:
                result['next']={'action':'goal','title':'Review your completed learning path',
                                'reason':'All learning milestones are complete. Review the work and decide whether the overall goal has been met.'}
        return result

    @staticmethod
    def _recommend(state):
        def next_action(action,title,reason): return {'action':action,'title':title,'reason':reason}
        if state['goal_status'] != 'active':
            reason='This goal is paused; resume it before planning more work.' if state['goal_status']=='paused' else 'This goal is marked complete. You can review its saved work.'
            return next_action('goal','Review this goal',reason)
        if state['milestone_status'] == 'completed':
            return next_action('next_step','Continue to the next step','You explicitly completed this milestone. Choose the next unfinished topic.')
        has_notes = any(note.get('has_content', True) for note in state['notes'])
        if not state['materials'] and not has_notes:
            return next_action('source','Add your first source','No material or note is attached to this step yet. Import a source or write what you already know.')
        if not state['studies']:
            return next_action('study','Record what you studied','Having a document does not mean it was studied. Log a session after doing the work.')
        if not has_notes:
            return next_action('note','Capture your takeaway','You logged study, but have not saved a note explaining this topic in your own words.')
        attempt = state['attempt']
        if not attempt:
            return next_action('assess','Start a source-based check','Your work and note are saved. Start with source recall; a deeper concept check is optional.')
        if attempt['score']/max(1,attempt['total']) < PASS_RATIO:
            return next_action('review','Review and try again',f"Your latest check was {attempt['score']}/{attempt['total']}. Revisit the linked sources and the questions you missed.")
        if attempt.get('check_kind')=='recall':
            return next_action('complete','Review your recall result',f"You scored {attempt['score']}/{attempt['total']} on source recall. Decide whether you can explain and apply the topic before marking it complete; recall alone does not establish understanding.")
        return next_action('complete','Review and finish this step',f"You logged study, saved a note and scored {attempt['score']}/{attempt['total']}. Mark the milestone complete when you feel ready; this is not a claim of mastery.")

    def complete_step(self, step_id, *, ready_confirmed=False):
        snapshot = self.snapshot(step_id)
        if snapshot['milestone_status'] == 'completed': return snapshot
        if snapshot['next']['action'] != 'complete': raise AmigoServiceError('Log study, save a note and pass a check before completing this guided step.')
        if snapshot['attempt'].get('check_kind')=='recall' and not ready_confirmed:
            raise AmigoServiceError('Confirm that you can explain and apply this topic; recall alone is not enough.')
        GoalService(self.db).complete_milestone(snapshot['milestone_id'])
        if snapshot['attempt'].get('check_kind')=='recall':
            self.learning.add_reflection(snapshot['topic_id'],'I confirmed I can explain this topic and work through an example after the source-recall check.')
        return self.snapshot(step_id)

    def next_for_goal(self, goal_id):
        steps = self.steps(goal_id)
        if not steps: return None
        step = next((step for step in steps if step['milestone_status'] != 'completed'),steps[-1])
        return self.snapshot(step['id'])

    def answer_next(self, goal_id=None):
        paths = self.paths()
        if goal_id is None:
            active = [path for path in paths if path['status']=='active']
            if not active: return 'Create a learning path to get a next step linked to your saved study progress.'
            if len(active)>1: return 'Which learning goal? ' + '; '.join(path['title'] for path in active) + '. Open Learning path to choose.'
            goal_id = active[0]['id']
        state = self.next_for_goal(goal_id)
        if state is None: return 'This goal has no learning path yet. Open Learning path to add a few topics.'
        return f"{state['topic']} — {state['next']['title']}\n{state['next']['reason']}"
