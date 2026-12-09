from __future__ import annotations

import sys
import hashlib
from pathlib import Path

from PySide6.QtNetwork import QLocalServer, QLocalSocket

from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from .config import WAKE_WORD_ENABLED, prepare_app_directories
from .ui import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    from .theme import apply_theme
    apply_theme(app)
    from .fonts import ensure_fonts
    ensure_fonts()
    app.setApplicationName("Amigo")
    app.setOrganizationName("Amigo")
    app.setQuitOnLastWindowClosed(False)
    # One tray companion per user avoids competing microphone listeners.
    instance_name = "amigo-companion-" + hashlib.sha256(str(Path.home()).encode()).hexdigest()[:16]
    socket = QLocalSocket()
    socket.connectToServer(instance_name)
    if socket.waitForConnected(250):
        socket.disconnectFromServer()
        return 0
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    if not server.listen(instance_name):
        QMessageBox.information(None, "Amigo is already running", "Open Amigo from its system tray icon.")
        return 0
    try:
        # Prepare local roots before any UI or workspace action can use them.
        prepare_app_directories()
        window = MainWindow()
    except (OSError, RuntimeError) as exc:
        QMessageBox.critical(None, "Amigo could not start", str(exc))
        return 1

    def show_existing() -> None:
        while server.hasPendingConnections():
            connection = server.nextPendingConnection()
            connection.close()
            connection.deleteLater()
        window.show_and_focus()

    server.newConnection.connect(show_existing)
    # Manual launches show the companion first. Closing hides it to the tray;
    # local wake detection can bring the compact companion back later.
    window.show_and_focus()
    if WAKE_WORD_ENABLED:
        from PySide6.QtCore import QTimer
        QTimer.singleShot(500, window._start_wake_listener)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
