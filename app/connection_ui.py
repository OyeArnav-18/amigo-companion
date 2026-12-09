"""Inspect the local Ollama service without blocking the desktop UI."""
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QComboBox, QDialog, QLabel, QPushButton, QVBoxLayout
import requests

from .config import OLLAMA_BASE_URL, OLLAMA_MODEL, OLLAMA_PRACTICE_MODEL, PROJECT_ROOT


class ConnectionCheck(QThread):
    checked = Signal(list, str)

    def run(self) -> None:
        try:
            response = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=3)
            response.raise_for_status()
            models = [item["name"] for item in response.json().get("models", [])
                      if isinstance(item, dict) and isinstance(item.get("name"), str)]
            message = (f"Connected. Chat model: {OLLAMA_MODEL}" if OLLAMA_MODEL in models
                       else "Ollama is running. Select an installed model below.")
            if not models:
                message = "Ollama is running. Download a model in Ollama, then check again."
            self.checked.emit(models, message)
        except (requests.RequestException, ValueError, KeyError, TypeError):
            self.checked.emit([], "Cannot reach Ollama. Start Ollama, then check again.")


class ConnectionDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("AMIGO · Local AI")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        title = QLabel("Your AI stays on this computer")
        title.setStyleSheet("font-size: 16pt; font-weight: 600; color: #253D39")
        layout.addWidget(title)
        layout.addWidget(QLabel(f"Ollama address: {OLLAMA_BASE_URL}"))
        layout.addWidget(QLabel(f"Quiz model: {OLLAMA_PRACTICE_MODEL}"))
        self.status = QLabel("Checking local AI…")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.models = QComboBox()
        layout.addWidget(self.models)
        self.save = QPushButton("Use selected chat model after restarting")
        self.save.clicked.connect(self.save_model)
        self.save.setEnabled(False)
        layout.addWidget(self.save)
        self.retry = QPushButton("Check connection again")
        self.retry.clicked.connect(self.check)
        layout.addWidget(self.retry)
        hint = QLabel("Voice listening works locally and can be paused from AMIGO’s tray menu. "
                      "Your goals, notes and calendar remain available while AI is offline.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.worker = None
        self.check()

    def check(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        self.retry.setEnabled(False)
        self.worker = ConnectionCheck(self)
        self.worker.checked.connect(self.show_result)
        self.worker.finished.connect(lambda: self.retry.setEnabled(True))
        self.worker.start()

    def show_result(self, models: list, message: str) -> None:
        self.status.setText(message)
        self.models.clear()
        self.models.addItems(models)
        if OLLAMA_MODEL in models:
            self.models.setCurrentText(OLLAMA_MODEL)
        self.save.setEnabled(bool(models))

    def save_model(self) -> None:
        from dotenv import set_key
        model = self.models.currentText()
        if not model:
            return
        try:
            set_key(str(PROJECT_ROOT / ".env"), "OLLAMA_MODEL", model)
        except OSError as exc:
            self.status.setText(f"Could not save the setting: {exc}")
            return
        self.status.setText(f"Saved {model}. Restart AMIGO to apply the chat model. Source quizzes use the quiz model shown above.")

    def closeEvent(self, event) -> None:
        if self.worker is not None and self.worker.isRunning():
            event.ignore()
            self.status.setText("Finishing the connection check. Close again in a moment.")
            return
        super().closeEvent(event)

    def reject(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        super().reject()
