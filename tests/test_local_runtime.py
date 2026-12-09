import unittest
from unittest.mock import patch
import requests

from app.local_runtime import ensure_ollama_running


class LocalRuntimeTests(unittest.TestCase):
    def test_running_ollama_is_reused(self):
        with patch.dict("os.environ", {"AMIGO_OLLAMA_EXECUTABLE": "ollama.exe"}), \
             patch("app.local_runtime.Path.is_file", return_value=True), \
             patch("app.local_runtime.requests.get") as get, \
             patch("app.local_runtime.subprocess.Popen") as start:
            ensure_ollama_running()
            get.assert_called_once()
            start.assert_not_called()

    def test_remote_endpoint_never_launches_a_local_server(self):
        with patch.dict("os.environ", {"AMIGO_OLLAMA_EXECUTABLE": "ollama.exe"}), \
             patch("app.local_runtime.Path.is_file", return_value=True), \
             patch("app.local_runtime.OLLAMA_BASE_URL", "http://example.com:11434"), \
             patch("app.local_runtime.subprocess.Popen") as start:
            ensure_ollama_running()
            start.assert_not_called()

    def test_explicit_runtime_starts_without_shell_and_uses_configured_storage(self):
        with patch.dict("os.environ", {"AMIGO_OLLAMA_EXECUTABLE": "D:/AMIGO/Ollama/ollama.exe",
                                      "AMIGO_OLLAMA_MODELS": "D:/AMIGO/Models"}), \
             patch("app.local_runtime.Path.is_file", return_value=True), \
             patch("app.local_runtime.requests.get", side_effect=[requests.ConnectionError(), unittest.mock.Mock()]), \
             patch("app.local_runtime.subprocess.Popen") as start:
            ensure_ollama_running()
            args, kwargs = start.call_args
            self.assertEqual(["D:/AMIGO/Ollama/ollama.exe", "serve"], args[0])
            self.assertEqual("D:/AMIGO/Models", kwargs["env"]["OLLAMA_MODELS"])
            self.assertNotIn("shell", kwargs)
