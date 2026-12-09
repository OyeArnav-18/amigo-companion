import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile
import unittest
from pathlib import Path
from datetime import date,timedelta
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from app.glance_ui import GlancePanel
from app.services import GoalService
from app.today import TodayService
from app.storage import SqliteDatabase
from app.ui import MainWindow


class GlanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_saved_tasks_and_deadlines_refresh_without_invented_progress(self):
        with tempfile.TemporaryDirectory() as folder:
            db = SqliteDatabase(Path(folder)/'test.sqlite3',copy_legacy=False)
            panel = GlancePanel(db)
            self.assertEqual('No tasks planned yet',panel.tasks.text())
            self.assertEqual('No due dates this week',panel.deadlines.text())
            service = GoalService(db)
            goal = service.create_goal('Learn Python', target_date=date.today()+timedelta(days=3))
            milestone = service.add_milestone(goal['id'],'Finish exercises',target_date=date.today()+timedelta(days=1))
            today = TodayService(db)
            task = today.add_activity_item('Practice lists',goal_id=goal['id'])
            panel.refresh()
            self.assertIn('Practice lists',panel.tasks.text())
            self.assertIn('Tomorrow',panel.deadlines.text())
            self.assertEqual(0,panel.progress.value())
            today.complete_activity_item(task['id'])
            service.complete_milestone(milestone['id'])
            panel.refresh()
            self.assertIn('1/1 done',panel.today_button.text())
            self.assertEqual(100,panel.progress.value())
            self.assertNotIn('Finish exercises',panel.deadlines.text())
            panel.deleteLater()

    def test_native_maximize_reveals_workspace_and_compact_restores_sidebar(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            db = SqliteDatabase(root/'test.sqlite3',copy_legacy=False)
            with patch('app.ui.APP_DATA_DIR',root), patch.object(MainWindow,'_check_status'), patch('app.ui.WAKE_WORD_ENABLED',False):
                window = MainWindow(db)
                window.show()
                self.app.processEvents()
                self.assertTrue(window.glance_panel.isVisible())
                window.showMaximized()
                for _ in range(3): self.app.processEvents()
                self.assertTrue(window._expanded)
                self.assertTrue(window.workspace_frame.isVisible())
                window.set_expanded(False)
                self.app.processEvents()
                self.assertFalse(window.isMaximized())
                self.assertTrue(window.glance_panel.isVisible())
                window._quitting=True
                window.close()
                window.deleteLater()
                self.app.processEvents()
