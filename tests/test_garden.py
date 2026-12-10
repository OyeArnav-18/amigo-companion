from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import Qt, QRect
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.features import LearningService
from app.fonts import ensure_fonts
from app.garden import GardenService
from app.garden_ui import GardenCanvas, GardenDialog
from app.services import ActivityService, GoalService, KnowledgeLinkService
from app.storage import SqliteDatabase, _now
from app.today import TodayService
from app.today_ui import TodayPanel


class GardenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        ensure_fonts()

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.db=SqliteDatabase(Path(self.temp.name)/'amigo.sqlite3',copy_legacy=False)
        self.goals=GoalService(self.db);self.activities=ActivityService(self.db)

    def fixture(self):
        goal=self.goals.create_goal('Revise structures and unions')
        topic=KnowledgeLinkService(self.db).link_topic_to_goal(goal['id'],'DSA')['topic_id']
        linked=self.activities.log_activity('Compared structure and union memory',goal_ids=[goal['id']],duration_minutes=20,reflection='Separate members versus shared storage.')
        self.activities.log_activity('Read unrelated OS notes',reflection='OS work stays outside the DSA goal.')
        milestone=self.goals.add_milestone(goal['id'],'Review member access')
        self.goals.complete_milestone(milestone['id'])
        learning=LearningService(self.db)
        learning.add_reflection(topic,'Self-review: I need more practice with pointer access.')
        learning.set_state(topic,'learning')
        return goal,topic,linked

    def test_history_keeps_unlinked_work_and_scopes_goal_evidence(self):
        goal,topic,linked=self.fixture();service=GardenService(self.db)
        self.assertEqual({'total':4,'activities':2,'milestones':1,'learning':1},service.summary())
        rows=service.history(goal['id'])
        self.assertEqual(3,len(rows))
        self.assertNotIn('Read unrelated OS notes',[r['title'] for r in rows])
        self.assertEqual(1,len([r for r in rows if r['kind']=='learning']))
        self.assertEqual(3,service.plants()[1]['total'])

    def test_empty_garden_has_seed_and_no_invented_work(self):
        service=GardenService(self.db)
        self.assertEqual(0,service.plants()[0]['stage'])
        self.assertEqual([],service.history())
        dialog=GardenDialog(self.db);dialog.show();self.app.processEvents()
        self.assertEqual(0,dialog.history_list.count())
        self.assertEqual([],dialog.canvas.leaf_regions)
        self.assertIn('No work',dialog.history_hint.text())
        dialog.close();dialog.deleteLater();self.app.processEvents()

    def test_history_pagination_has_stable_non_overlapping_identities(self):
        self.fixture();service=GardenService(self.db)
        first=service.history(limit=2);second=service.history(limit=2,offset=2)
        self.assertEqual(4,len({r['key'] for r in first+second}))
        self.assertEqual(service.history(),first+second)

    def test_activity_evidence_does_not_double_count_same_activity(self):
        goal,topic,linked=self.fixture()
        with self.db.connection() as db:
            db.execute("INSERT INTO learning_evidence(id,topic_id,evidence_type,summary,source_id,created_at) VALUES(?,?,'activity',?,?,?)",
                       ('echo',topic,'Echo of a recorded activity',linked['id'],_now()))
        self.assertEqual(4,GardenService(self.db).summary()['total'])

    def test_animated_leaf_opens_its_record_and_does_not_write_progress(self):
        self.fixture()
        before=GardenService(self.db).history()
        dialog=GardenDialog(self.db);dialog.resize(760,650);dialog.show();self.app.processEvents()
        dialog.canvas.grow_animation.setCurrentTime(580);dialog.canvas.grow_animation.stop()
        dialog.canvas._grow(1);self.app.processEvents();dialog.canvas.repaint()
        self.assertEqual(4,len(dialog.canvas.leaf_regions))
        region,record=dialog.canvas.leaf_regions[1]
        QTest.mouseClick(dialog.canvas,Qt.MouseButton.LeftButton,pos=region.boundingRect().center().toPoint())
        self.app.processEvents()
        self.assertEqual(record['key'],dialog.history_list.currentItem().data(Qt.ItemDataRole.UserRole)['key'])
        self.assertIn(record['title'],dialog.detail.toPlainText())
        self.assertIn(record['detail'],dialog.detail.toPlainText())
        self.assertEqual(before,GardenService(self.db).history())
        self.assertLessEqual(dialog.minimumSizeHint().height(),650)
        dialog.close();dialog.deleteLater();self.app.processEvents()

    def test_choosing_goal_filters_timeline_and_animation_finishes(self):
        goal,topic,linked=self.fixture();dialog=GardenDialog(self.db)
        dialog.plant_choice.setCurrentIndex(dialog.plant_choice.findData(goal['id']))
        self.assertEqual(3,dialog.history_list.count())
        dialog.canvas.grow_animation.setCurrentTime(580)
        self.assertEqual(1.0,dialog.canvas._reveal)
        self.assertTrue(dialog.detail.isReadOnly())
        dialog.close();dialog.deleteLater();self.app.processEvents()

    def test_preview_plant_is_clickable_and_opens_the_selected_goal(self):
        goal,topic,linked=self.fixture();panel=TodayPanel(self.db)
        panel.resize(740,500);panel.show();self.app.processEvents()
        activated=[];panel.garden_preview.plantActivated.connect(activated.append)
        rect,goal_id=panel.garden_preview.plant_regions[1]
        with patch('app.today_ui.GardenDialog') as dialog_class:
            QTest.mouseClick(panel.garden_preview,Qt.MouseButton.LeftButton,pos=rect.center().toPoint())
            dialog_class.assert_called_once_with(self.db,panel,goal_id=goal['id'])
        self.assertEqual([goal['id']],activated)
        panel.close();panel.deleteLater();self.app.processEvents()

    def test_focus_and_long_checklist_rows_have_room_for_wrapped_text(self):
        self.goals.create_goal('Complete work for mini project external')
        title='Prepare the mini project demonstration and explain how the saved learning evidence is connected'
        TodayService(self.db).add_activity_item(title)
        panel=TodayPanel(self.db);panel.resize(740,500);panel.show();self.app.processEvents()
        panel._fit_component_heights();self.app.processEvents()
        for widget,card in ((panel.priority_list,panel.focus_card),(panel.activity_list,panel.activity_card)):
            self.assertGreaterEqual(widget.item(0).sizeHint().height(),32)
            self.assertGreaterEqual(widget.height(),widget.item(0).sizeHint().height()+8)
            bottom=widget.mapTo(card,widget.rect().bottomRight()).y()
            self.assertLess(bottom,card.height())
        self.assertGreater(panel.garden_preview.height(),75)
        panel.close();panel.deleteLater();self.app.processEvents()

    def test_sizing_a_checked_item_does_not_complete_it_again_or_reenter_refresh(self):
        service=TodayService(self.db)
        task=service.add_activity_item('Mini project lab')
        service.complete_activity_item(task['id'])
        panel=TodayPanel(self.db);panel.resize(740,480);panel.show();self.app.processEvents()
        with patch.object(panel.today,'complete_activity_item',side_effect=AssertionError('Sizing is read-only')):
            panel._fit_component_heights();panel.resize(760,480);self.app.processEvents()
        self.assertEqual(1,GardenService(self.db).summary()['activities'])
        panel.close();panel.deleteLater();self.app.processEvents()


if __name__=='__main__':unittest.main()
