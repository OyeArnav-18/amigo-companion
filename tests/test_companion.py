import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication
from app.storage import SqliteDatabase
from app.ui import MainWindow
from app.window_mode import companion_geometry, window_command


class WindowModeTests(unittest.TestCase):
    def test_corner_geometry_fits_small_large_and_offset_displays(self):
        for x, y, width, height in ((0, 0, 1280, 680), (1920, -120, 1920, 1040),
                                    (-800, 0, 800, 560), (0, 0, 3840, 2120)):
            px, py, pw, ph = companion_geometry(x, y, width, height)
            self.assertEqual(x + width - 16, px + pw)
            self.assertEqual(y + height - 16, py + ph)
            self.assertGreaterEqual(px, x)
            self.assertGreaterEqual(py, y)
            self.assertLess(pw * ph / (width * height), 0.5 if width < 1000 else 0.28)

    def test_only_explicit_window_commands_are_intercepted(self):
        self.assertEqual("expanded", window_command("Amigo, expand window!"))
        self.assertEqual("compact", window_command("Please make smaller."))
        self.assertIsNone(window_command("Explain how to expand a business"))
        self.assertIsNone(window_command("Create a small window example in Python"))

    def test_window_commands_preserve_conversation_and_do_not_call_model(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            db = SqliteDatabase(root / "test.sqlite3", copy_legacy=False)
            with patch("app.ui.APP_DATA_DIR", root), patch("app.ui.PROJECT_ROOT", root), \
                 patch.object(MainWindow, "_check_status"), patch("app.ui.WAKE_WORD_ENABLED", False):
                window = MainWindow(db)
                window.show_and_focus()
                app.processEvents()
                self.assertFalse(window.workspace_frame.isVisible())
                self.assertFalse(window.navigation.isVisible())
                self.assertTrue(window.expand_button.isVisible())
                original_store = window.store
                with patch("app.ui.AgentWorker") as model_worker:
                    for command, expanded in (("expand Amigo", True), ("compact mode", False), ("Show my goals", True)):
                        window.input_box.setPlainText(command)
                        window.send_message()
                        app.processEvents()
                        self.assertEqual(expanded, window._expanded)
                        self.assertEqual(expanded, window.workspace_frame.isVisible())
                        self.assertIs(original_store, window.store)
                    model_worker.assert_not_called()
                self.assertEqual(6, len(window.store.recent_messages(10)))
                self.assertIs(window.goals_panel, window.workspace_stack.currentWidget())
                window.set_expanded(True)
                window.hide()
                window._show_popup_from_wake()
                self.assertFalse(window._expanded)
                self.assertEqual(6, window.workspace_stack.count())
                window._quitting = True
                window.close()
                window.deleteLater()
                app.processEvents()


if __name__ == "__main__":
    unittest.main()
