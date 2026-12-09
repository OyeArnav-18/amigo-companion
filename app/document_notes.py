"""PDF notes with persistent purpose, programme/event links and scoped retrieval."""
from pathlib import Path
import json
import re
import uuid
from .domain import AmigoServiceError
from .knowledge import KnowledgeService, _safe_root, _safe_relative_file
from .services import ActivityService,KnowledgeLinkService
from .storage import _now

LINKS={'goal':('goals','goal_id','Goal'),'project':('projects','project_id','Programme / project'),
       'activity':('activities','activity_id','Activity'),'event':('calendar_events','calendar_event_id','Event'),
       'session':('planned_sessions','planned_session_id','Study session')}


class DocumentNotesService:
    def __init__(self,database,knowledge=None):
        self.db=database
        self.knowledge=knowledge or KnowledgeService(database)

    def targets(self):
        result=[]
        with self.db.connection() as connection:
            for kind,(table,column,label) in LINKS.items():
                for row in connection.execute(f'SELECT id,title FROM {table} ORDER BY created_at DESC LIMIT 40'):
                    result.append({'kind':kind,'id':row['id'],'title':row['title'],'label':f"{label} · {row['title']}"})
        return result

    def _values(self,title,topic_name,collection,purpose,link_kind,link_id):
        title=str(title).strip();topic_name=str(topic_name).strip() or 'General'
        collection=str(collection).strip() or 'General';purpose=str(purpose).strip()
        if not title or len(title)>200:raise AmigoServiceError('Give these notes a title up to 200 characters.')
        if len(topic_name)>200 or len(collection)>120 or len(purpose)>2000:
            raise AmigoServiceError('Use a short topic and event/programme label, and keep the context under 2,000 characters.')
        if link_kind:
            if link_kind not in LINKS:raise AmigoServiceError('Choose a supported goal, programme, activity or event.')
            table,column,label=LINKS[link_kind]
            with self.db.connection() as connection:
                if not connection.execute(f'SELECT 1 FROM {table} WHERE id=?',(link_id,)).fetchone():
                    raise AmigoServiceError('That linked item no longer exists. Choose another item.')
        elif link_id:raise AmigoServiceError('Choose the type of item to link.')
        return title,topic_name,collection,purpose

    def import_pdf(self,source,title='',topic_name='General',collection='General',purpose='',link_kind=None,link_id=None):
        source=Path(source)
        if source.suffix.casefold()!='.pdf':raise AmigoServiceError('Choose a PDF file for PDF notes.')
        values=self._values(title or source.stem,topic_name,collection,purpose,link_kind,link_id)
        title,topic_name,collection,purpose=values
        folder=KnowledgeLinkService._safe_filename(collection)
        material=KnowledgeLinkService(self.db).import_material(source,[topic_name],subfolder=f'PDF Notes/{folder}')
        with self.db.connection() as connection:
            topic_id=ActivityService._get_or_create_topic(connection,topic_name)
            existing=connection.execute('SELECT id FROM document_notes WHERE material_id=? AND collection_label=? AND topic_id=?',
                                        (material.id,collection,topic_id)).fetchone()
            document_id=existing['id'] if existing else str(uuid.uuid4())
            fields={value[1]:None for value in LINKS.values()}
            if link_kind:fields[LINKS[link_kind][1]]=link_id
            timestamp=_now()
            connection.execute('''INSERT INTO document_notes(id,material_id,title,topic_id,collection_label,purpose,
                    goal_id,project_id,activity_id,calendar_event_id,planned_session_id,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,purpose=excluded.purpose,
                    goal_id=excluded.goal_id,project_id=excluded.project_id,activity_id=excluded.activity_id,
                    calendar_event_id=excluded.calendar_event_id,planned_session_id=excluded.planned_session_id,updated_at=excluded.updated_at''',
                (document_id,material.id,title,topic_id,collection,purpose,fields['goal_id'],fields['project_id'],fields['activity_id'],
                 fields['calendar_event_id'],fields['planned_session_id'],timestamp,timestamp))
            if fields['goal_id']:
                connection.execute('INSERT OR IGNORE INTO goal_topics(goal_id,topic_id,created_at) VALUES(?,?,?)',(fields['goal_id'],topic_id,timestamp))
        if link_kind=='project':
            from .features import ProjectService
            ProjectService(self.db).link(link_id,'material',material.id)
        self.knowledge.index_material(material.id)
        return self.get(document_id)

    def list_notes(self):
        with self.db.connection() as connection:
            return [dict(row) for row in connection.execute('''SELECT d.*,t.name AS topic_name,m.relative_path,
                    s.status AS index_status,s.error_message FROM document_notes d JOIN topics t ON t.id=d.topic_id
                    JOIN materials m ON m.id=d.material_id LEFT JOIN material_index_state s ON s.material_id=d.material_id
                    ORDER BY d.updated_at DESC,d.title COLLATE NOCASE''')]

    def get(self,document_id):
        with self.db.connection() as connection:
            row=connection.execute('''SELECT d.*,t.name AS topic_name,m.relative_path,m.size_bytes,
                    s.status AS index_status,s.error_message,s.character_count,s.indexed_at
                FROM document_notes d JOIN topics t ON t.id=d.topic_id JOIN materials m ON m.id=d.material_id
                LEFT JOIN material_index_state s ON s.material_id=d.material_id WHERE d.id=?''',(document_id,)).fetchone()
            if not row:raise AmigoServiceError('These PDF notes are no longer registered.')
            result=dict(row);result['linked_context']='';result['link_kind']=None;result['link_id']=None
            for kind,(table,column,label) in LINKS.items():
                if row[column]:
                    linked=connection.execute(f'SELECT title FROM {table} WHERE id=?',(row[column],)).fetchone()
                    result['linked_context']=f"{label}: {linked['title']}" if linked else f'{label}: unavailable'
                    result['link_kind']=kind;result['link_id']=row[column];break
        return result

    def update(self,document_id,*,title,topic_name,collection,purpose,link_kind=None,link_id=None):
        document=self.get(document_id)
        title,topic_name,collection,purpose=self._values(title,topic_name,collection,purpose,link_kind,link_id)
        fields={value[1]:None for value in LINKS.values()}
        if link_kind:fields[LINKS[link_kind][1]]=link_id
        with self.db.connection() as connection:
            topic_id=ActivityService._get_or_create_topic(connection,topic_name)
            other=connection.execute('SELECT id FROM document_notes WHERE material_id=? AND collection_label=? AND topic_id=? AND id!=?',
                                     (document['material_id'],collection,topic_id,document_id)).fetchone()
            if other:raise AmigoServiceError('This PDF is already registered under that label and topic.')
            connection.execute('''UPDATE document_notes SET title=?,topic_id=?,collection_label=?,purpose=?,goal_id=?,project_id=?,
                activity_id=?,calendar_event_id=?,planned_session_id=?,updated_at=? WHERE id=?''',
                (title,topic_id,collection,purpose,fields['goal_id'],fields['project_id'],fields['activity_id'],fields['calendar_event_id'],fields['planned_session_id'],_now(),document_id))
            connection.execute('INSERT OR IGNORE INTO material_topics(material_id,topic_id) VALUES(?,?)',(document['material_id'],topic_id))
            if fields['goal_id']:connection.execute('INSERT OR IGNORE INTO goal_topics(goal_id,topic_id,created_at) VALUES(?,?,?)',(fields['goal_id'],topic_id,_now()))
        if link_kind=='project':
            from .features import ProjectService
            ProjectService(self.db).link(link_id,'material',document['material_id'])
        return self.get(document_id)

    def material_path(self,document_id):
        document=self.get(document_id)
        return _safe_relative_file(_safe_root(self.knowledge.materials_root,'Materials'),document['relative_path'],'PDF notes')

    def passages(self,document_id,query='',limit=5):
        document=self.get(document_id)
        self.material_path(document_id)
        if document['index_status']!='indexed':
            detail=document.get('error_message') or 'Text indexing is not ready.'
            raise AmigoServiceError(f'The PDF is saved, but its contents cannot be used yet. {detail}')
        hits=self.knowledge.search(query,material_id=document['material_id'],limit=limit) if query.strip() else []
        if hits:return hits
        with self.db.connection() as connection:
            total=connection.execute('SELECT COUNT(*) FROM knowledge_chunks WHERE material_id=?',(document['material_id'],)).fetchone()[0]
            if total==0:return []
            offsets=sorted({round(index*(total-1)/max(1,min(limit,total)-1)) for index in range(min(limit,total))})
            rows=[]
            for offset in offsets:
                row=connection.execute('''SELECT id,note_id,material_id,title,body,source_path,source_locator
                    FROM knowledge_chunks WHERE material_id=? ORDER BY part_no,id LIMIT 1 OFFSET ?''',(document['material_id'],offset)).fetchone()
                if row:rows.append(dict(row))
        return rows

    def preview(self,document_id):
        document=self.get(document_id)
        if document['index_status']!='indexed':return 'The PDF is saved. '+str(document.get('error_message') or 'Its text has not been indexed yet.')
        try:passages=self.passages(document_id,limit=7)
        except AmigoServiceError as exc:return str(exc)
        return '\n\n'.join(f"{passage['source_locator'] or 'Excerpt'}\n{passage['body']}" for passage in passages)[:18000]

    def context_text(self,document_id):
        document=self.get(document_id)
        return json.dumps({key:document.get(key) for key in ('title','topic_name','collection_label','purpose','linked_context')},ensure_ascii=False)

    def find_mentions(self,prompt):
        def normalized(value):
            return ' '.join(re.sub(r'[^\w]+',' ',value.casefold()).split())
        text=' '+normalized(prompt)+' '
        documents=self.list_notes()
        def mentioned(value):
            label=normalized(value)
            return len(label)>=4 and label!='general' and ' '+label+' ' in text
        titles=[document for document in documents if mentioned(document['title'])]
        return titles or [document for document in documents if mentioned(document['collection_label'])]

    def set_chat_context(self,conversation_id,document_id):
        if document_id:self.get(document_id)
        with self.db.connection() as connection:
            if document_id:
                connection.execute('''INSERT INTO conversation_document_context(conversation_id,document_note_id,updated_at) VALUES(?,?,?)
                    ON CONFLICT(conversation_id) DO UPDATE SET document_note_id=excluded.document_note_id,updated_at=excluded.updated_at''',
                    (conversation_id,document_id,_now()))
            else:connection.execute('DELETE FROM conversation_document_context WHERE conversation_id=?',(conversation_id,))

    def chat_context(self,conversation_id):
        with self.db.connection() as connection:
            row=connection.execute('SELECT document_note_id FROM conversation_document_context WHERE conversation_id=?',(conversation_id,)).fetchone()
        return row['document_note_id'] if row else None
