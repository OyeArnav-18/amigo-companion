import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from app.personal_files import find_personal_items, open_personal_item
from app.agent import DesktopAgent


class PersonalFilesTests(unittest.TestCase):
    def test_desktop_scope_documents_and_ambiguity(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            roots = {name: base / name for name in ('Desktop', 'Documents', 'Downloads')}
            for root in roots.values(): root.mkdir()
            for name in ('Desktop', 'Documents'):
                (roots[name] / 'Project notes.pdf').write_text('test')
            (roots['Desktop'] / 'My project').mkdir()
            self.assertEqual(2, len(find_personal_items('Project notes.pdf', roots=roots)['matches']))
            result = find_personal_items('Project notes.pdf on my desktop', roots=roots)
            self.assertEqual(str(roots['Desktop'] / 'Project notes.pdf'), result['matches'][0]['path'])
            self.assertEqual('folder', find_personal_items('Desktop/My project', roots=roots)['matches'][0]['type'])
            with patch('app.personal_files.os.startfile', create=True) as opened:
                message = open_personal_item(str(roots['Desktop'] / 'Project notes.pdf'), roots=roots)
                self.assertIn('Opened', message)
                opened.assert_called_once()

    def test_open_rejects_outside_roots_and_programs(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            desktop = base / 'Desktop'; desktop.mkdir()
            outside = base / 'outside.pdf'; outside.write_text('test')
            executable = desktop / 'program.exe'; executable.write_text('test')
            with patch('app.personal_files.os.startfile', create=True) as opened:
                for path in (outside, executable, desktop / '..' / 'outside.pdf'):
                    self.assertIn('Could not open', open_personal_item(str(path), roots={'Desktop': desktop}))
                opened.assert_not_called()

    def test_agent_open_choice_does_not_change_write_routing(self):
        agent = DesktopAgent(); agent.stage = 2
        candidates = [{'path': 'C:/Desktop/notes.pdf', 'type': 'file', 'score': 100}, {'path': 'C:/Documents/notes.pdf', 'type': 'file', 'score': 100}]
        with patch('app.agent.find_workspace_items', return_value={'ok': True, 'matches': []}), \
             patch('app.personal_files.find_personal_items', return_value={'matches': candidates, 'truncated': False}) as search, \
             patch('app.personal_files.open_personal_item', return_value='Opened chosen file') as opened:
            self.assertIn('Choose the file', agent.respond('open notes.pdf', []))
            opened.assert_not_called()
            self.assertEqual('Opened chosen file', agent.respond('the second one', []))
            opened.assert_called_once_with('C:/Documents/notes.pdf')
            search.reset_mock()
            agent.respond('delete notes.pdf', [])
            search.assert_not_called()

    def test_app_name_is_not_mistaken_for_a_photo(self):
        agent = DesktopAgent(); agent.stage = 2
        with patch('app.agent.find_workspace_items', return_value={'ok': True, 'matches': []}), \
             patch('app.personal_files.find_personal_items', return_value={'matches': [{'path': 'C:/Downloads/WhatsApp Image.jpeg', 'type': 'file', 'score': 60}]}), \
             patch('app.agent.execute_tool', return_value={'ok': True, 'message': 'Launched WhatsApp.'}) as launch:
            self.assertEqual('Launched WhatsApp.', agent.respond('Open WhatsApp', []))
            launch.assert_called_once_with('open_application', {'app': 'WhatsApp'})
