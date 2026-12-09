"""Source-scoped practice and persistent, explicitly self-reviewed viva sessions."""
import json
import re
import uuid
from .domain import AmigoServiceError
from .features import LearningService
from .knowledge import KnowledgeService, _safe_root, _safe_relative_file
from .storage import _now
from .learning_path_assessment import recall_questions, fact_questions


class PracticeService:
    def __init__(self, database, knowledge=None):
        self.db = database
        self.knowledge = knowledge or KnowledgeService(database)

    def choices(self, topic_id=None):
        with self.db.connection() as connection:
            notes = connection.execute('SELECT n.id,n.title,n.topic_id,t.name FROM knowledge_notes n JOIN topics t ON t.id=n.topic_id ORDER BY n.updated_at DESC').fetchall()
            materials = connection.execute('''SELECT m.id,m.title,mt.topic_id,t.name FROM materials m
                JOIN material_topics mt ON mt.material_id=m.id JOIN topics t ON t.id=mt.topic_id
                JOIN material_index_state s ON s.material_id=m.id AND s.status='indexed' ORDER BY m.imported_at DESC''').fetchall()
        result=[];seen=set()
        for kind,rows in [('note',notes),('material',materials)]:
            for row in rows:
                if topic_id and row['topic_id']!=topic_id:continue
                if (kind,row['id']) in seen:continue
                seen.add((kind,row['id']))
                result.append({'kind':kind,'id':row['id'],'topic_id':row['topic_id'],
                               'label':f"{'Note' if kind=='note' else 'Material'} · {row['title']} · {row['name']}"})
        return result

    def source(self,kind,record_id,topic_id=None):
        if kind=='document':
            from .document_notes import DocumentNotesService
            doc=DocumentNotesService(self.db,self.knowledge).get(record_id)
            topic_id=doc['topic_id'];record_id=doc['material_id'];kind='material'
        if kind not in {'note','material','topic'}:raise AmigoServiceError('Choose a saved note, readable material or topic.')
        with self.db.connection() as connection:
            if kind=='note':
                note=self.knowledge.read_note(record_id)
                title=note['title'];topic_id=note['topic_id']
                where='c.note_id=?';args=(record_id,)
            elif kind=='material':
                row=connection.execute('''SELECT m.*,s.status FROM materials m LEFT JOIN material_index_state s ON s.material_id=m.id WHERE m.id=?''',(record_id,)).fetchone()
                if not row or row['status']!='indexed':raise AmigoServiceError('This material has no readable indexed text. Scanned PDFs need OCR first.')
                _safe_relative_file(_safe_root(self.knowledge.materials_root,'Materials'),row['relative_path'],'material')
                title=row['title']
                links=[r[0] for r in connection.execute('SELECT topic_id FROM material_topics WHERE material_id=?',(record_id,))]
                topic_id=topic_id if topic_id in links else (links[0] if links else None)
                where='c.material_id=?';args=(record_id,)
            else:
                row=connection.execute('SELECT name FROM topics WHERE id=?',(record_id,)).fetchone()
                if not row:raise AmigoServiceError('That topic no longer exists.')
                title=row['name'];topic_id=record_id
                where="(c.topic_id=? OR EXISTS(SELECT 1 FROM material_topics mt WHERE mt.material_id=c.material_id AND mt.topic_id=?)) AND (c.note_id IS NOT NULL OR s.status='indexed')"
                args=(record_id,record_id)
            base=' FROM knowledge_chunks c LEFT JOIN material_index_state s ON s.material_id=c.material_id WHERE '+where
            total=connection.execute('SELECT COUNT(*)'+base,args).fetchone()[0]
            offsets=range(total) if total<=8 else [round(index*(total-1)/7) for index in range(8)]
            chunks=[dict(connection.execute('SELECT c.*'+base+' ORDER BY CASE WHEN c.note_id IS NOT NULL THEN 0 ELSE 1 END,c.part_no,c.id LIMIT 1 OFFSET ?',(*args,offset)).fetchone()) for offset in offsets]
            topic=connection.execute('SELECT name FROM topics WHERE id=?',(topic_id,)).fetchone()
        if not chunks or not topic:raise AmigoServiceError('Save or index readable notes for this topic before starting practice.')
        if len(chunks)>8:
            chunks=[chunks[round(index*(len(chunks)-1)/7)] for index in range(8)]
        for chunk in chunks:
            chunk['body']=str(chunk['body'])[:1000]
            chunk['reference']=self.knowledge.source_path(chunk)+(f", {chunk['source_locator']}" if chunk['source_locator'] else '')
        return {'kind':kind,'id':record_id,'title':title,'topic_id':topic_id,'topic':{'name':topic['name']},'chunks':chunks,
                'sources':list(dict.fromkeys(chunk['reference'] for chunk in chunks))}

    def recall(self,source,count=5):
        questions=recall_questions(source['chunks'],count=count)
        for question in questions:question['practice_kind']='source_recall'
        quiz=LearningService(self.db).save_quiz(source['topic_id'],questions,source['sources'])
        quiz['title']=source['title']+' · source recall'
        quiz['practice_kind']='source_recall'
        with self.db.connection() as connection:connection.execute('UPDATE learning_quizzes SET title=? WHERE id=?',(quiz['title'],quiz['id']))
        return quiz

    def facts(self,source,count=5):
        questions=fact_questions(source['chunks'],count=count)
        quiz=LearningService(self.db).save_quiz(source['topic_id'],questions,source['sources'])
        quiz['title']=source['title']+' · notes quiz';quiz['practice_kind']='source_facts'
        with self.db.connection() as connection:connection.execute('UPDATE learning_quizzes SET title=? WHERE id=?',(quiz['title'],quiz['id']))
        return quiz

    def viva(self,source,count=5):
        count=max(1,min(int(count),8));items=[];seen=set()
        for chunk in source['chunks']:
            for sentence in re.split(r'(?<=[.!?])\s+|\n+',chunk['body']):
                sentence=sentence.strip().strip('#*- ')
                if not 5<=len(sentence.split())<=65 or sentence.casefold() in seen:continue
                seen.add(sentence.casefold())
                task=bool(re.match(r'^(?:\d+[.)]\s*)?(?:write|implement|create|design|simulate|develop|explain|describe|how|what|why)\b',sentence,re.I))
                focus=sentence
                prompt=('Talk through your approach to this task. What steps would you take, and why?' if task else
                        'Explain this idea in your own words. How does it connect to what you have studied?')
                if not task:
                    relation=re.match(r'(.{4,100}?)\s+(is|are|describes|measures|means|has|have|consists of)\s+(.+)',sentence,re.I)
                    if relation:
                        subject=relation.group(1)
                        focus=''
                        prompt=f'How would you explain {subject[0].lower()+subject[1:]} in your own words?'
                elif sentence.endswith('?'):
                    prompt=re.sub(r'^\d+[.)]\s*','',sentence)
                    focus='Answer this question from your notes, then compare with the source reminder.'
                items.append({'question':prompt,'focus':focus,'support_quote':sentence,'source_ref':chunk['reference'],
                              'support_label':'Source task reminder — this is not a worked answer.' if task else 'Compare your explanation with this source passage.'})
        if not items:raise AmigoServiceError('Add a few clear sentences to your notes before starting viva practice.')
        if len(items)>count:items=[items[round(i*(len(items)-1)/max(1,count-1))] for i in range(count)]
        return {'title':source['title']+' · viva practice','source':source,'questions':items,'sources':source['sources']}

    def save_viva(self,session,responses):
        questions=session['questions'];source=session['source']
        if len(responses)!=len(questions):raise AmigoServiceError('Review or skip each viva question before finishing.')
        clean=[]
        for response in responses:
            if response.get('rating') not in {'can_explain','needs_practice','skipped'}:raise AmigoServiceError('Choose a self-review for every question.')
            clean.append({'answer':str(response.get('answer') or '')[:6000],'rating':response['rating']})
        attempt_id=str(uuid.uuid4());timestamp=_now()
        confident=sum(r['rating']=='can_explain' for r in clean);practice=sum(r['rating']=='needs_practice' for r in clean)
        summary=f"Viva self-review: {confident} can explain, {practice} need practice, {len(clean)-confident-practice} skipped. Self-assessed; no automatic mark."
        with self.db.connection() as connection:
            connection.execute('''INSERT INTO viva_practice_attempts(id,topic_id,source_kind,source_id,title,questions_json,responses_json,created_at)
                VALUES(?,?,?,?,?,?,?,?)''',(attempt_id,source['topic_id'],source['kind'],source['id'],session['title'],json.dumps(questions),json.dumps(clean),timestamp))
            connection.execute('''INSERT INTO learning_evidence(id,topic_id,evidence_type,summary,source_id,created_at) VALUES(?,?,'reflection',?,?,?)''',
                               (str(uuid.uuid4()),source['topic_id'],summary,attempt_id,timestamp))
        return {'id':attempt_id,'summary':summary}

    def evidence_detail(self,row):
        lines=[row['summary']]
        with self.db.connection() as connection:
            viva=connection.execute('SELECT * FROM viva_practice_attempts WHERE id=?',(row.get('source_id'),)).fetchone()
            if viva:
                for index,(question,response) in enumerate(zip(json.loads(viva['questions_json']),json.loads(viva['responses_json'])),1):
                    lines += [f"\n{index}. {question['question']}\n{question['focus']}",
                              'Your response: '+(response['answer'] or '(No written response)'),
                              'Self-review: '+response['rating'].replace('_',' '),'Source: '+question['source_ref'],question['support_quote']]
            elif row['evidence_type']=='quiz':
                attempt=connection.execute('''SELECT a.*,q.questions_json,q.title FROM learning_quiz_attempts a JOIN learning_quizzes q ON q.id=a.quiz_id WHERE a.id=?''',(row.get('source_id'),)).fetchone()
                if attempt:
                    lines.append(attempt['title'])
                    for i,(question,answer) in enumerate(zip(json.loads(attempt['questions_json']),json.loads(attempt['answers_json'])),1):
                        choice=question['options'][answer] if isinstance(answer,int) and 0<=answer<len(question['options']) else '(No answer)'
                        lines += [f"\n{i}. {question['question']}",'Your answer: '+choice,'Answer key: '+question['options'][question['answer_index']],question['explanation']]
                        if not question.get('practice_kind'):lines.append('Older AI answer key: not source-validated. Review against your notes.')
        return '\n'.join(lines)
