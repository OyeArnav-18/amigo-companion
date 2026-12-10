"""A glanceable, database-backed companion sidebar."""
from datetime import date, datetime, timedelta
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QProgressBar, QWidget
from .today import TodayService


class GrowthTree(QWidget):
    activated = Signal()
    def __init__(self):
        super().__init__()
        self.stage = 0
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName('Open your garden and saved work')
        self.setFixedHeight(65)
        self.setToolTip('Growth reflects recorded activities and completed milestones.')

    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:self.activated.emit()
        else:super().mousePressEvent(event)

    def keyPressEvent(self,event):
        if event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter,Qt.Key.Key_Space):self.activated.emit()
        else:super().keyPressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(self.width() / 100, self.height() / 65)
        x, ground = 50, 57
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor('#DCE7D6'))
        painter.drawEllipse(int(x - 47), 40, 94, 22)
        painter.setPen(QPen(QColor('#71846A'), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(int(x), ground, int(x), 26 if self.stage == 0 else 12)
        for dx, dy in ((-14, 30), (14, 24)):
            painter.drawLine(int(x), dy + 13, int(x + dx), dy)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor('#8EAD7B'))
        painter.drawEllipse(int(x - 24), 22, 22, 13)
        painter.setBrush(QColor('#527D61'))
        painter.drawEllipse(int(x + 2), 16, 23, 14)
        if self.stage >= 1:
            for dx, dy, size, color in ((-25, 12, 29, '#85A77A'), (-10, 2, 32, '#5B8564'), (10, 8, 30, '#6F956C')):
                painter.setBrush(QColor(color))
                painter.drawEllipse(int(x + dx), dy, size, size)
        if self.stage >= 3:
            painter.setBrush(QColor('#D4B978'))
            for dx, dy in ((-12, 23), (17, 19), (5, 9)):
                painter.drawEllipse(int(x + dx), dy, 5, 5)
        painter.end()


class GlancePanel(QFrame):
    pageRequested = Signal(str)

    def __init__(self, database, parent=None):
        super().__init__(parent)
        self.db = database
        self.today = TodayService(database)
        self.setObjectName('glancePanel')
        self.setFixedWidth(180)
        self.setStyleSheet('''
            QFrame#glancePanel { background: #EAF0E4; border: 1px solid #D5DFCF; border-radius: 14px; }
            QLabel { background: transparent; color: #30483B; font-family: 'Segoe UI'; font-size: 9pt; }
            QLabel#glanceHeading { font-size: 11pt; font-weight: 700; }
            QLabel#glanceMeta { font-size: 8pt; color: #52684F; }
            QPushButton { text-align: left; background: transparent; border: none; color: #30483B;
                          padding: 3px 0; min-height: 14px; font-size: 9pt; font-weight: 600; }
            QPushButton:hover { color: #182D20; background: #DDE7D5; }
            QProgressBar { border: none; background: #D3DDCD; border-radius: 3px; max-height: 5px; }
            QProgressBar::chunk { background: #527D61; border-radius: 3px; }
        ''')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(4)
        heading = QLabel('My day')
        heading.setObjectName('glanceHeading')
        layout.addWidget(heading)
        self.tree = GrowthTree()
        self.tree.activated.connect(lambda:self.pageRequested.emit('garden'))
        self.tree.setFixedSize(54, 65)
        garden = QHBoxLayout()
        garden.setSpacing(5)
        garden.addWidget(self.tree)
        garden_text = QVBoxLayout()
        garden_text.setSpacing(3)
        garden.addLayout(garden_text, 1)
        layout.addLayout(garden)
        self.goal = QLabel()
        self.goal.setWordWrap(True)
        self.goal.setMaximumHeight(34)
        garden_text.addWidget(self.goal)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        garden_text.addWidget(self.progress)
        self.growth_text = QLabel()
        self.growth_text.setObjectName('glanceMeta')
        self.growth_text.setWordWrap(True)
        garden_text.addWidget(self.growth_text)
        self.today_button = QPushButton('Today →')
        self.today_button.clicked.connect(lambda: self.pageRequested.emit('today'))
        layout.addWidget(self.today_button)
        self.tasks = QLabel()
        self.tasks.setWordWrap(True)
        self.tasks.setMaximumHeight(66)
        layout.addWidget(self.tasks)
        self.due_button = QPushButton('Coming up →')
        self.due_button.clicked.connect(lambda: self.pageRequested.emit('calendar'))
        layout.addWidget(self.due_button)
        self.deadlines = QLabel()
        self.deadlines.setWordWrap(True)
        self.deadlines.setMaximumHeight(65)
        layout.addWidget(self.deadlines)
        self.learning_button = QPushButton('Learning path →')
        self.learning_button.clicked.connect(lambda: self.pageRequested.emit('path'))
        layout.addWidget(self.learning_button)
        layout.addStretch(1)
        self.refresh()

    def refresh(self):
        day = date.today()
        goals = self.today.active_goal_preview(1)
        goal = goals[0] if goals else None
        self.current_goal_id = goal["id"] if goal else None
        activities = int(goal.get('activity_count', 0)) if goal else 0
        done = int(goal.get('milestone_completed', 0)) if goal else 0
        total = int(goal.get('milestone_total', 0)) if goal else 0
        self.goal.setText(self._short(goal['title'], 40) if goal else 'Your growth starts here')
        self.goal.setToolTip(goal['title'] if goal else 'Add a goal in the full workspace to start tracking growth.')
        self.progress.setValue(round(done * 100 / total) if total else 0)
        self.progress.setVisible(bool(total))
        self.growth_text.setText(f'{done}/{total} milestones · {activities} activities' if total else
                                 f'{activities} activities logged' if goal else 'Plant a goal. Take a small step.')
        self.tree.stage = min(4, done + activities // 3 + bool(done or activities))
        self.tree.update()
        items = self.today.activity_items(day)
        pending = [item for item in items if item['status'] == 'pending']
        completed = len(items) - len(pending)
        self.today_button.setText(f'Today · {completed}/{len(items)} done →' if items else 'Today →')
        visible = pending[:2]
        self.tasks.setText('\n'.join('○ ' + self._short(item['title'], 31) for item in visible) +
                           (f'\n+{len(pending)-2} more' if len(pending) > 2 else '') if pending else
                           'All planned tasks done ✓' if items else 'No tasks planned yet')
        self.tasks.setToolTip('\n'.join(item['title'] for item in pending))
        horizon = (day + timedelta(days=7)).isoformat()
        with self.db.connection() as connection:
            rows = connection.execute('''
                SELECT title, target_date, 'Goal' AS kind FROM goals
                  WHERE status='active' AND target_date IS NOT NULL AND target_date <= ?
                UNION ALL
                SELECT m.title, m.target_date, 'Milestone' AS kind FROM milestones m JOIN goals g ON g.id=m.goal_id
                  WHERE m.status='pending' AND g.status='active' AND m.target_date IS NOT NULL AND m.target_date <= ?
                ORDER BY target_date, title
            ''', (horizon, horizon)).fetchall()
        due = [dict(row) for row in rows]
        seen_events = set()
        now = datetime.now().astimezone()
        for offset in range(8):
            for event in self.today.calendar.entries_for_day(day + timedelta(days=offset)):
                key = (event.kind, event.id)
                if key in seen_events or datetime.fromisoformat(event.ends_at).astimezone() <= now:
                    continue
                seen_events.add(key)
                due.append({'title': event.title, 'target_date': max(day, datetime.fromisoformat(event.starts_at).astimezone().date()).isoformat(), 'kind': 'Calendar'})
        due.sort(key=lambda row: (row['target_date'], row['title']))
        def label(item):
            delta = (date.fromisoformat(item['target_date']) - day).days
            when = f'{-delta}d overdue' if delta < 0 else 'Today' if delta == 0 else 'Tomorrow' if delta == 1 else f'In {delta}d'
            return f"{when} · {self._short(item['title'], 22)}"
        self.deadlines.setText('\n'.join(label(item) for item in due[:2]) +
                               (f'\n+{len(due)-2} more' if len(due) > 2 else '') if due else 'No due dates this week')
        self.deadlines.setToolTip('\n'.join(f"{item['target_date']} · {item['title']}" for item in due))
        self.due_button.setText('Due dates →' if rows else 'Coming up →')
        # Goal/milestone deadlines are edited in Goals, calendar entries in Calendar.
        try:
            self.due_button.clicked.disconnect()
        except RuntimeError:
            pass
        self.due_button.clicked.connect(lambda: self.pageRequested.emit('goals' if rows else 'calendar'))

    @staticmethod
    def _short(text, limit):
        return text if len(text) <= limit else text[:limit-1].rstrip() + '…'
