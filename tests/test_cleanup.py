import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication,QMessageBox
from app.cleanup import CleanupSession,scan_folder,recycle_selected
from app.cleanup_ui import CleanupDialog
from app.agent import DesktopAgent


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)/'Downloads'; self.root.mkdir()
        (self.root/'report.pdf').write_bytes(b'original report contents')
        (self.root/'report (1).pdf').write_bytes(b'original report contents')
        (self.root/'different version.pdf').write_bytes(b'different report contents')
        (self.root/'lesson.ipynb').write_text('{"cells": []}')
        (self.root/'lesson.py').write_text('print("keep")')
        self.roots = patch('app.cleanup.personal_roots',return_value={'Downloads':self.root,'Desktop':self.root})
        self.roots.start(); self.addCleanup(self.roots.stop)

    def test_duplicate_scan_compares_contents_keeps_one_and_does_not_write(self):
        before = {p.name:p.read_bytes() for p in self.root.iterdir()}
        plan = scan_folder(self.root)
        self.assertEqual(1,len(plan.candidates))
        candidate = plan.candidates[0]
        self.assertNotEqual(candidate.file.path,candidate.keeper)
        self.assertEqual(candidate.file.path.read_bytes(),candidate.keeper.read_bytes())
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.root.iterdir()})

    def test_recorded_followups_keep_location_and_update_filters_without_model(self):
        agent=DesktopAgent();agent.stage=2
        history=[]
        turns=['Help me clean up my Downloads', 'Downloads is the folder',
               'yes the desktop folder Downloads where all the files get downloaded',
               'remove duplicates of all files in the past 10 days',
               'no i mean in the past 10 days keep only one of them',
               'can you check on your own', 'delete all Python notebooks in the past month']
        with patch.object(agent,'_ollama_chat',side_effect=AssertionError('Model should not be needed')):
            for prompt in turns:
                answer=agent.respond(prompt,history)
                self.assertIn('Scanned',answer)
                history += [{'role':'user','content':prompt},{'role':'assistant','content':answer}]
        self.assertEqual(self.root,agent.cleanup_session.root)
        self.assertEqual('notebooks',agent.cleanup_session.plan.category)
        self.assertEqual(30,agent.cleanup_session.plan.days)
        self.assertEqual(['lesson.ipynb'],[item.file.path.name for item in agent.cleanup_session.plan.candidates])
        self.assertTrue((self.root/'lesson.ipynb').exists())
        self.assertIn('Review cleanup',agent.respond('yes',history))
        self.assertTrue((self.root/'lesson.ipynb').exists())

    def test_scope_and_date_filter_recovered_from_saved_user_history(self):
        session=CleanupSession()
        history=[{'role':'user','content':'scan Downloads and delete Python notebooks in the last month'}]
        session.handle('only the past 10 days',history)
        self.assertEqual('notebooks',session.plan.category)
        self.assertEqual(10,session.plan.days)

    def test_recycle_requires_confirmed_selection_and_keeps_original(self):
        plan=scan_folder(self.root)
        with self.assertRaises(ValueError): recycle_selected(plan,[0])
        calls=[]
        result=recycle_selected(plan,[0],confirmed=True,recycle=calls.append)
        self.assertEqual([str(plan.candidates[0].file.path)],calls)
        self.assertEqual(1,len(result['moved']))
        self.assertNotIn(str(plan.candidates[0].keeper),calls)

    def test_changed_candidate_or_keeper_is_not_removed(self):
        for change in ('candidate','keeper'):
            plan=scan_folder(self.root)
            item=plan.candidates[0]
            target=item.file.path if change=='candidate' else item.keeper
            old=target.read_bytes(); target.write_bytes(b'changed contents')
            calls=[]
            result=recycle_selected(plan,[0],confirmed=True,recycle=calls.append)
            self.assertEqual([],calls)
            self.assertEqual(1,len(result['skipped']))
            target.write_bytes(old)

    def test_cleanup_context_does_not_intercept_open_or_unrelated_chat(self):
        session=CleanupSession();session.handle('scan Downloads',[])
        self.assertIsNone(session.handle('Open Desktop',[]))
        self.assertIsNone(session.handle('Explain recursion',[]))
        self.assertIsNone(session.handle('What did I learn last week?',[]))

    def test_new_conversation_clears_pending_cleanup_and_file_choices(self):
        agent=DesktopAgent();agent.stage=2
        agent.respond('scan Downloads',[])
        agent._pending_personal_open=[{'path':'old'}]
        agent.reset_conversation()
        self.assertIsNone(agent.cleanup_session.plan)
        self.assertIsNone(agent._pending_personal_open)

    def test_review_starts_unchecked_and_declining_confirmation_changes_nothing(self):
        app=QApplication.instance() or QApplication([])
        dialog=CleanupDialog(scan_folder(self.root))
        self.assertEqual([],dialog.indices())
        self.assertFalse(dialog.remove.isEnabled())
        dialog.table.item(0,0).setCheckState(Qt.CheckState.Checked)
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.No), patch('app.cleanup_ui.RecycleWorker') as worker:
            dialog.confirm_removal()
            worker.assert_not_called()
        dialog.close();dialog.deleteLater();app.processEvents()
