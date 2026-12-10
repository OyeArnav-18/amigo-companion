"""Read-only garden views derived from recorded work, with stable evidence identities."""
from __future__ import annotations

from .services import ProgressQuery


class GardenService:
    def __init__(self, database):
        self.db = database

    @staticmethod
    def _records_sql(goal_id=None):
        activity_where = "EXISTS (SELECT 1 FROM activity_goals ag WHERE ag.activity_id=a.id AND ag.goal_id=?)" if goal_id else "1=1"
        milestone_where = "m.goal_id=?" if goal_id else "1=1"
        learning_where = "EXISTS (SELECT 1 FROM goal_topics gt WHERE gt.topic_id=e.topic_id AND gt.goal_id=?)" if goal_id else "1=1"
        duplicate_scope = " AND EXISTS (SELECT 1 FROM activity_goals echo WHERE echo.activity_id=a2.id AND echo.goal_id=?)" if goal_id else ""
        sql = f"""
            SELECT 'activity:'||a.id AS key,'activity' AS kind,a.title,a.reflection AS detail,
                   a.occurred_at AS recorded_at,a.duration_minutes AS minutes,a.status,NULL AS score
            FROM activities a WHERE {activity_where}
            UNION ALL
            SELECT 'milestone:'||m.id,'milestone',m.title,'Completed milestone',
                   COALESCE(m.completed_at,m.updated_at),NULL,'completed',NULL
            FROM milestones m WHERE m.status='completed' AND {milestone_where}
            UNION ALL
            SELECT 'learning:'||e.id,'learning',t.name,e.summary,e.created_at,NULL,e.evidence_type,e.score
            FROM learning_evidence e JOIN topics t ON t.id=e.topic_id
            WHERE e.evidence_type<>'state_change' AND {learning_where}
              AND NOT (e.evidence_type='activity' AND EXISTS (SELECT 1 FROM activities a2 WHERE a2.id=e.source_id{duplicate_scope}))
        """
        return sql, (goal_id, goal_id, goal_id, goal_id) if goal_id else ()

    def history(self, goal_id=None, *, limit=100, offset=0):
        sql, parameters = self._records_sql(goal_id)
        with self.db.connection() as db:
            rows = db.execute(f"SELECT * FROM ({sql}) ORDER BY recorded_at DESC,key DESC LIMIT ? OFFSET ?",
                              (*parameters, max(1, min(1000, int(limit))), max(0, int(offset)))).fetchall()
        return [dict(row) for row in rows]

    def summary(self, goal_id=None):
        sql, parameters = self._records_sql(goal_id)
        with self.db.connection() as db:
            counts = dict(db.execute(f"""SELECT COUNT(*) AS total,
                COALESCE(SUM(kind='activity'),0) AS activities,
                COALESCE(SUM(kind='milestone'),0) AS milestones,
                COALESCE(SUM(kind='learning'),0) AS learning FROM ({sql})""", parameters).fetchone())
        return counts

    def plants(self):
        global_counts = self.summary()
        plants = [{'id': '', 'title': 'All your work', 'status': 'active', **global_counts}]
        for goal in ProgressQuery(self.db).goal_summaries():
            plants.append({'id': str(goal['id']), 'title': str(goal['title']), 'status': goal['status'], **self.summary(goal['id'])})
        for plant in plants:
            # Recorded effort grows the illustration; it is not an assessment of mastery.
            total = plant['total']
            plant['stage'] = 0 if not total else min(4, 1 + total // 3)
        return plants


def record_label(record):
    if record['kind'] == 'activity':
        return 'Activity' if record['status'] == 'completed' else 'Partial activity'
    if record['kind'] == 'milestone':
        return 'Completed milestone'
    if record['status'] == 'quiz':
        return 'Quiz' + (f" · {round(record['score']*100)}%" if record['score'] is not None else '')
    return 'Study evidence' if record['status'] != 'reflection' else 'Reflection / self-review'
