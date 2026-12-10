from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication, QDialog

from app.features import ProjectService
from app.product_ui import GoalManagerPanel
from app.projects_ui import ProjectEditorDialog, ProjectsPanel
from app.services import GoalService
from app.storage import SqliteDatabase


class ProjectsPanelActionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])
        # Offscreen Qt does not discover Windows user fonts automatically.
        for name in ('segoeui.ttf','seguisb.ttf','consola.ttf'):
            path=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/name
            if path.exists():QFontDatabase.addApplicationFont(str(path))

    def test_study_hub_creation_and_ask_button_work(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = SqliteDatabase(Path(directory) / "amigo.sqlite3", copy_legacy=False)
            panel = ProjectsPanel(database)
            prompt_messages: list[str] = []
            panel.askRequested.connect(prompt_messages.append)
            with patch("app.projects_ui.ProjectEditorDialog") as dialog_class:
                dialog = dialog_class.return_value
                dialog.exec.return_value = QDialog.DialogCode.Accepted
                dialog.values.return_value = {
                    "title": "Biology revision",
                    "description": "Collect study work in one place.",
                    "kind": "study",
                    "target_date": None,
                }

                panel.add_study_button.trigger()

            projects = ProjectService(database).list_projects()
            self.assertEqual(1, len(projects))
            self.assertEqual("study", projects[0]["kind"])
            self.assertEqual("Biology revision", panel.title_label.text())
            self.assertTrue(panel.ask_button.isEnabled())

            panel.ask_button.trigger()

            self.assertEqual(1, len(prompt_messages))
            self.assertIn("Biology revision", prompt_messages[0])
            self.assertIn("What should I work on next?", prompt_messages[0])
            panel.deleteLater()
            self.application.processEvents()

    def test_existing_milestone_button_completes_and_reopens(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = SqliteDatabase(Path(directory) / "amigo.sqlite3", copy_legacy=False)
            goals = GoalService(database)
            goal = goals.create_goal("Prepare for exam")
            milestone = goals.add_milestone(goal["id"], "Finish practice set")
            panel = GoalManagerPanel(database)
            panel._refresh_goals(goal["id"])
            existing_button = panel.complete_milestone_button

            self.assertEqual("Mark complete", existing_button.text())
            existing_button.click()
            self.assertIs(existing_button, panel.complete_milestone_button)
            self.assertEqual("Reopen milestone", existing_button.text())
            self.assertEqual("completed", goals.list_milestones(goal["id"])[0]["status"])

            existing_button.click()
            self.assertEqual("Mark complete", existing_button.text())
            self.assertEqual("pending", goals.list_milestones(goal["id"])[0]["status"])
            panel.deleteLater()
            self.application.processEvents()

    def test_small_hub_opens_typed_link_without_horizontal_overflow(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database=SqliteDatabase(Path(directory)/'amigo.sqlite3',copy_legacy=False)
            goal=GoalService(database).create_goal('Revise structures and unions for the practical examination')
            service=ProjectService(database)
            hub=service.create_project('DSA structures and unions revision with a long title',kind='study')
            service.link(hub['id'],'goal',goal['id'])
            panel=ProjectsPanel(database);panel.resize(650,440);panel.show();self.application.processEvents()
            self.assertLessEqual(panel.minimumSizeHint().width(),650)
            for button in (panel.open_button,panel.link_button,panel.more_button):
                point=button.mapTo(panel,QPoint(0,0))
                self.assertGreaterEqual(point.x(),0)
                self.assertLessEqual(point.x()+button.width(),panel.width())
            opened=[];panel.openRequested.connect(lambda kind,record:opened.append((kind,record)))
            panel.open_button.click()
            self.assertEqual([('goal',goal['id'])],opened)
            self.assertEqual(0,panel.related_list.horizontalScrollBar().maximum())
            panel.close();panel.deleteLater();self.application.processEvents()

    def test_goal_history_and_plan_fit_without_outer_scroll(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database=SqliteDatabase(Path(directory)/'amigo.sqlite3',copy_legacy=False)
            goal=GoalService(database).create_goal('Complete work for mini project external')
            panel=GoalManagerPanel(database);panel.resize(650,440);panel.show();self.application.processEvents()
            self.assertLessEqual(panel.minimumSizeHint().width(),650)
            self.assertLessEqual(panel.minimumSizeHint().height(),440)
            self.assertEqual(['Plan','Sources','Activity','History'],[panel.detail_tabs.tabText(i) for i in range(4)])
            panel.detail_tabs.setCurrentIndex(3);self.application.processEvents()
            self.assertTrue(panel.event_list.isVisible())
            self.assertIn('Goal created',panel.event_list.item(0).text())
            self.assertEqual(Qt.ScrollBarPolicy.ScrollBarAlwaysOff,panel.event_list.horizontalScrollBarPolicy())
            panel.close();panel.deleteLater();self.application.processEvents()


if __name__ == "__main__":
    unittest.main()
