"""Read-only personal learning context, rebuilt from saved records on every request."""
import json,re
from datetime import datetime


def wants_learning_summary(prompt):
    text=' '.join(str(prompt).casefold().split())
    if re.match(r'^(?:create|write|save|delete|remove|record|log|add|update)\b',text):return False
    return bool(re.search(r'\b(?:how am i (?:doing|progressing)|show (?:me )?my (?:learning|progress)|summari[sz]e my (?:learning|progress))\b',text)) or bool(re.search(r'\b(?:what (?:have|did) i (?:learn|learned|learnt|study|studied|cover|covered|work on)|my (?:learnings?|learning progress|study progress)|what (?:are|is) my (?:learnings?|progress)|(?:which|what) (?:topics|events|materials|notes) (?:have i|did i)|what (?:do you know|have you recorded) about me|what have i (?:uploaded|added))\b',text))


class LearningMemory:
    def __init__(self,database):self.db=database
    def snapshot(self):
        with self.db.connection() as db:
            topics=[dict(r) for r in db.execute('''SELECT t.id,t.name,COALESCE(s.state,'unassessed') AS state,
              (SELECT COUNT(*) FROM activity_topics a WHERE a.topic_id=t.id) AS activities,
              (SELECT COUNT(*) FROM learning_evidence e WHERE e.topic_id=t.id) AS evidence
              FROM topics t LEFT JOIN topic_learning_state s ON s.topic_id=t.id ORDER BY t.name LIMIT 40''')]
            materials=[dict(r) for r in db.execute('''SELECT m.title,m.imported_at,COALESCE(i.status,'not indexed') AS status,
              GROUP_CONCAT(DISTINCT t.name) AS topics,GROUP_CONCAT(DISTINCT d.collection_label) AS collections FROM materials m
              LEFT JOIN material_index_state i ON i.material_id=m.id LEFT JOIN material_topics mt ON mt.material_id=m.id
              LEFT JOIN topics t ON t.id=mt.topic_id LEFT JOIN document_notes d ON d.material_id=m.id GROUP BY m.id ORDER BY m.imported_at DESC LIMIT 30''')]
            notes=[dict(r) for r in db.execute('SELECT n.title,t.name AS topic FROM knowledge_notes n JOIN topics t ON t.id=n.topic_id ORDER BY n.updated_at DESC LIMIT 15')]
            activities=[dict(r) for r in db.execute('SELECT title,occurred_at,reflection FROM activities ORDER BY occurred_at DESC LIMIT 12')]
            attempts=[dict(r) for r in db.execute('''SELECT t.name AS topic,q.title,a.score,a.total,a.created_at FROM learning_quiz_attempts a
              JOIN learning_quizzes q ON q.id=a.quiz_id JOIN topics t ON t.id=q.topic_id ORDER BY a.created_at DESC LIMIT 10''')]
            reflections=[dict(r) for r in db.execute("SELECT t.name AS topic,e.summary,e.created_at FROM learning_evidence e JOIN topics t ON t.id=e.topic_id WHERE e.evidence_type IN ('reflection','application') ORDER BY e.created_at DESC LIMIT 10")]
            events=[dict(r) for r in db.execute('SELECT title,starts_at,ends_at,status FROM calendar_events ORDER BY starts_at DESC LIMIT 12')]
        return dict(topics=topics,materials=materials,notes=notes,activities=activities,attempts=attempts,reflections=reflections,events=events)
    def context(self,limit=2200):
        data=self.snapshot()
        # Prioritize the library and real study evidence. Do not send full PDFs or history.
        compact={'materials':[{'title':m['title'][:100],'topics':m['topics'],'status':m['status'],'labels':m['collections']} for m in data['materials'][:8]],
                 'learning':[{'topic':t['name'],'state':t['state'],'activities':t['activities'],'evidence':t['evidence']} for t in data['topics'][:8]],
                 'recent_work':[a['title'][:100] for a in data['activities'][:3]],
                 'practice':[{'topic':a['topic'],'score':a['score'],'total':a['total']} for a in data['attempts'][:3]],
                 'self_reviews':[{'topic':r['topic'],'summary':r['summary'][:180]} for r in data['reflections'][:2]],'events':[{'title':e['title'],'date':e['starts_at'],'status':e['status']} for e in data['events'][:3]]}
        # Drop complete records to respect the prompt budget; never cut JSON mid-record.
        while len(json.dumps(compact,ensure_ascii=False))>limit:
            key=max(compact,key=lambda k:len(json.dumps(compact[k],ensure_ascii=False)) if len(compact[k])>1 else 0)
            if len(compact[key])<=1:break
            compact[key].pop()
        return json.dumps(compact,ensure_ascii=False)
    def answer(self,prompt=''):
        data=self.snapshot();lines=['Here is what I have recorded about your learning so far:']
        if data['materials'] or data['notes']:
            lines+=['\nMaterials and notes you added (most recent):']
            lines += [f"• {m['title']} — {m['topics'] or 'General'} ({m['status']}){(' · notes for '+m['collections']) if m['collections'] and m['collections']!='General' else ''}." for m in data['materials'][:15]]
            lines += [f"• Note: {n['title']} — {n['topic']}." for n in data['notes'][:8]]
        else:lines+=['No materials or notes have been added yet.']
        recorded=[t for t in data['topics'] if t['activities'] or t['evidence'] or t['state'] not in {'not_encountered','unassessed'}]
        if recorded:
            lines+=['\nRecorded topic progress:']
            lines += [f"• {t['name']}: {t['state'].replace('_',' ')}; {t['activities']} logged activities, {t['evidence']} evidence records." for t in recorded[:12]]
        if data['activities']:
            lines+=['\nRecent work you logged:']+[f"• {a['title']} ({a['occurred_at'][:10]})." for a in data['activities'][:5]]
        if data['attempts']:
            lines+=['\nRecorded practice results:']+[f"• {a['topic']}: {a['score']}/{a['total']} on {a['created_at'][:10]}." for a in data['attempts'][:5]]
        if data['reflections']:
            lines+=['\nYour saved reflections/self-reviews:']+[f"• {r['topic']}: {r['summary'][:240]}" for r in data['reflections'][:4]]
        if data['events']:
            lines+=['\nCalendar events:']
            for event in data['events'][:6]:
                try:
                    end=datetime.fromisoformat(event['ends_at']);past=end<(datetime.now().astimezone() if end.tzinfo else datetime.now())
                except ValueError:past=False
                status='cancelled' if event['status']=='cancelled' else 'date has passed; attendance not recorded' if past else 'scheduled'
                lines.append(f"• {event['title']} — {event['starts_at'][:16].replace('T',' ')} ({status}).")
        if not data['activities']:lines+=['\nNo study sessions have been logged yet. I can see the materials you added and your practice records; uploads alone do not establish understanding.']
        else:lines+=['\nAdded materials, logged study and assessment evidence are kept separately; none alone establishes mastery.']
        return '\n'.join(lines)
