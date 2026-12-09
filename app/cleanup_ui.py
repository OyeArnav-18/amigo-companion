"""User-reviewed cleanup; no files are preselected and no deletion is automatic."""
from datetime import datetime
import threading
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QAbstractItemView, QHeaderView, QMessageBox)
from .cleanup import human_size, recycle_selected


class RecycleWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    def __init__(self, plan, indices, parent=None):
        super().__init__(parent)
        self.plan, self.indices = plan, indices
        self.cancel_event = threading.Event()
    def run(self):
        try:
            self.completed.emit(recycle_selected(self.plan, self.indices, confirmed=True, cancel_event=self.cancel_event))
        except Exception as exc:
            self.failed.emit(str(exc))


class CleanupDialog(QDialog):
    cleanupCompleted = Signal(str)
    refineRequested = Signal(str)
    def __init__(self, plan, parent=None):
        super().__init__(parent)
        self.plan = plan
        self.worker = None
        self.setWindowTitle('AMIGO · Review cleanup')
        self.resize(900, 520)
        layout = QVBoxLayout(self)
        title = QLabel('Choose what you want to clear')
        title.setStyleSheet('font-size: 17pt; font-weight: 600; color: #253D39')
        layout.addWidget(title)
        scope = QLabel(plan.scope)
        scope.setWordWrap(True)
        layout.addWidget(scope)
        filters = QHBoxLayout()
        for label, prompt in (("Exact duplicates", "Show duplicate files"), ("Largest files", "Show largest files"),
                              ("Python notebooks", "Only Python notebooks"), ("Installers / archives", "Only installers and archives")):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, text=prompt: self.refine(text))
            filters.addWidget(button)
        layout.addLayout(filters)
        self.status = QLabel('Nothing selected. Original keeper copies are excluded from this list.' if plan.category == 'duplicates' else 'Nothing selected. Review each file before removing it.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.table = QTableWidget(len(plan.candidates), 5)
        self.table.setHorizontalHeaderLabels(['File', 'Size', 'Created', 'Reason / copy kept', 'Location'])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 220); self.table.setColumnWidth(1, 85); self.table.setColumnWidth(2, 100); self.table.setColumnWidth(3, 220)
        for row, candidate in enumerate(plan.candidates):
            file = candidate.file
            item = QTableWidgetItem(file.path.name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            self.table.setItem(row, 0, item)
            reason = f'Keep: {candidate.keeper.relative_to(plan.root)}' if candidate.keeper else candidate.reason
            for column, text in enumerate((human_size(file.size), datetime.fromtimestamp(file.created).strftime('%d %b %Y'), reason, str(file.path.parent.relative_to(plan.root)) if file.path.parent != plan.root else '(scan folder)'), 1):
                cell = QTableWidgetItem(text); cell.setToolTip(str(candidate.keeper) if column == 3 and candidate.keeper else str(file.path) if column == 4 else text); self.table.setItem(row, column, cell)
        self.table.itemChanged.connect(self.update_selection)
        layout.addWidget(self.table, 1)
        note = QLabel('Files go to the Recycle Bin so you can restore them. Disk space is reclaimed when you empty the Bin. Changed files and missing keeper copies are skipped.')
        note.setWordWrap(True)
        layout.addWidget(note)
        row = QHBoxLayout()
        self.select_all = QPushButton('Select listed files')
        self.select_all.clicked.connect(lambda: self.set_selection(True))
        row.addWidget(self.select_all)
        self.clear = QPushButton('Clear selection')
        self.clear.clicked.connect(lambda: self.set_selection(False))
        row.addWidget(self.clear)
        row.addStretch()
        self.remove = QPushButton('Move selected to Recycle Bin')
        self.remove.setEnabled(False)
        self.remove.clicked.connect(self.confirm_removal)
        row.addWidget(self.remove)
        layout.addLayout(row)

    def refine(self, prompt):
        if self.worker and self.worker.isRunning(): return
        self.accept()
        self.refineRequested.emit(prompt)

    def indices(self):
        return [row for row in range(self.table.rowCount()) if self.table.item(row,0).checkState() == Qt.CheckState.Checked]

    def set_selection(self, selected):
        for row in range(self.table.rowCount()):
            item = self.table.item(row,0)
            if item.flags() & Qt.ItemFlag.ItemIsEnabled:
                item.setCheckState(Qt.CheckState.Checked if selected else Qt.CheckState.Unchecked)

    def update_selection(self, *_):
        indices = self.indices()
        self.remove.setEnabled(bool(indices) and not (self.worker and self.worker.isRunning()))
        self.status.setText(f'{len(indices)} selected · {human_size(sum(self.plan.candidates[i].file.size for i in indices))} in file sizes')

    def confirm_removal(self):
        indices = self.indices()
        if not indices or self.worker and self.worker.isRunning(): return
        names = '\n'.join(str(self.plan.candidates[i].file.path) for i in indices[:12])
        extra = f'\n…and {len(indices)-12} more listed files' if len(indices) > 12 else ''
        answer = QMessageBox.question(self, 'Move reviewed files to Recycle Bin?',
            f'Move these {len(indices)} selected files to the Recycle Bin?\n\n{names}{extra}',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes: return
        for widget in (self.table,self.select_all,self.clear,self.remove): widget.setEnabled(False)
        self.status.setText('Rechecking files and moving the confirmed selection…')
        self.worker = RecycleWorker(self.plan, indices, self)
        self.worker.completed.connect(self.show_result)
        self.worker.failed.connect(lambda message: self.status.setText('Cleanup could not finish: ' + message))
        self.worker.finished.connect(self.finished_work)
        self.worker.start()

    def show_result(self, result):
        moved = set(result['moved'])
        for row, candidate in enumerate(self.plan.candidates):
            if str(candidate.file.path) in moved:
                item = self.table.item(row,0)
                item.setCheckState(Qt.CheckState.Unchecked)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
        message = f"Moved {len(moved)} files to the Recycle Bin."
        if result['skipped']: message += f" Skipped {len(result['skipped'])}: " + '; '.join(result['skipped'][:4])
        self.status.setText(message)
        self.cleanupCompleted.emit(message + ' Restore them from the Recycle Bin if needed.')

    def finished_work(self):
        for widget in (self.table,self.select_all,self.clear): widget.setEnabled(True)
        self.remove.setEnabled(bool(self.indices()))

    def reject(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel_event.set()
            self.status.setText('Stopping after the current file; close when finished.')
            return
        super().reject()

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.worker.cancel_event.set(); event.ignore(); return
        super().closeEvent(event)
