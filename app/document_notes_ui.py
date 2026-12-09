from pathlib import Path
from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QDialog,QDialogButtonBox,QFileDialog,QFormLayout,QHBoxLayout,QLabel,QLineEdit,
    QListWidgetItem,QMessageBox,QPlainTextEdit,QPushButton,QVBoxLayout,QWidget,QComboBox,QMenu,QToolButton)
from .document_notes import DocumentNotesService
from .domain import AmigoServiceError
from .document_widgets import ElidedDocumentLabel


class PDFNoteDialog(QDialog):
    def __init__(self,service,source='',document=None,parent=None):
        super().__init__(parent)
        document=document or {}
        self.setWindowTitle('About these PDF notes')
        self.resize(510,390)
        layout=QVBoxLayout(self)
        intro=QLabel('Keep a local copy and give Amigo the context behind it. Your original PDF stays unchanged.')
        intro.setWordWrap(True);layout.addWidget(intro)
        form=QFormLayout()
        self.title=QLineEdit(document.get('title') or Path(source).stem)
        self.topic=QLineEdit(document.get('topic_name') or 'General')
        self.collection=QLineEdit(document.get('collection_label') or '')
        self.collection.setPlaceholderText('e.g. AI workshop, College fest, Python course')
        self.purpose=QPlainTextEdit(document.get('purpose') or '')
        self.purpose.setPlaceholderText('What are these notes for? Anything Amigo should know?')
        self.purpose.setMaximumHeight(90)
        self.link=QComboBox();self.link.addItem('No existing item — use the label above',None)
        for target in service.targets():
            self.link.addItem(target['label'],(target['kind'],target['id']))
            if (target['kind'],target['id'])==(document.get('link_kind'),document.get('link_id')):
                self.link.setCurrentIndex(self.link.count()-1)
        for label,control in [('Title',self.title),('Topic',self.topic),('Event / programme',self.collection),('Context',self.purpose),('Connect to',self.link)]:form.addRow(label,control)
        layout.addLayout(form)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
        self.service=service

    def values(self):
        link=self.link.currentData() or (None,None)
        return dict(title=self.title.text(),topic_name=self.topic.text(),collection=self.collection.text(),
                    purpose=self.purpose.toPlainText(),link_kind=link[0],link_id=link[1])

    def _accept(self):
        try:self.service._values(**self.values())
        except AmigoServiceError as exc:QMessageBox.warning(self,'Check the details',str(exc));return
        self.accept()


class PDFImportWorker(QThread):
    imported=Signal(object)
    failed=Signal(str)
    def __init__(self,service,source,values,parent=None):
        super().__init__(parent);self.service=service;self.source=source;self.values=values
    def run(self):
        try:document=self.service.import_pdf(self.source,**self.values)
        except Exception as exc:self.failed.emit(str(exc))
        else:self.imported.emit(document)


class DocumentNotesMixin:
    def _build_pdf_page(self):
        self.documents=DocumentNotesService(self.database,self.knowledge)
        self._document_id=None;self._pdf_worker=None;self._note_dirty=False;self._loading_note=False
        self.add_pdf_button=QPushButton('+ Add PDF notes…')
        self.add_pdf_button.setObjectName('primaryAction');self.add_pdf_button.clicked.connect(self._import_pdf)
        self.pdf_page=QWidget();layout=QVBoxLayout(self.pdf_page);layout.setContentsMargins(0,0,0,0);layout.setSpacing(6)
        self.pdf_heading=ElidedDocumentLabel();self.pdf_heading.setObjectName('documentTitle')
        self.pdf_heading.setStyleSheet("font-family:'Segoe UI';font-size:13pt;font-weight:600;color:#253D39;")
        self.pdf_heading.setFixedHeight(30)
        self.pdf_context=ElidedDocumentLabel();self.pdf_context.setFixedHeight(22)
        self.pdf_state=ElidedDocumentLabel();self.pdf_state.setObjectName('footnote');self.pdf_state.setFixedHeight(20)
        self.pdf_preview=QPlainTextEdit();self.pdf_preview.setReadOnly(True);self.pdf_preview.setMinimumHeight(110)
        self.pdf_preview.setPlaceholderText('Readable text preview. Open the PDF for its original layout.')
        self.pdf_details=QPlainTextEdit();self.pdf_details.setReadOnly(True);self.pdf_details.setMaximumHeight(125);self.pdf_details.hide()
        actions=QHBoxLayout();actions.setSpacing(5)
        self.open_pdf_button=QPushButton('Open PDF');self.open_pdf_button.clicked.connect(self._open_pdf)
        self.use_pdf_button=QPushButton('Ask');self.use_pdf_button.setToolTip('Use this PDF in chat');self.use_pdf_button.clicked.connect(lambda:self._ask_pdf(''))
        self.practice_pdf_button=QPushButton('Practise');self.practice_pdf_button.setObjectName('primaryAction');self.practice_pdf_button.clicked.connect(self._practise_current_note)
        self.edit_pdf_button=QPushButton('Edit context',self.pdf_page);self.edit_pdf_button.clicked.connect(self._edit_pdf);self.edit_pdf_button.hide()
        self.ask_pdf_button=QPushButton('Summarise notes',self.pdf_page)
        self.ask_pdf_button.clicked.connect(lambda:self._ask_pdf('Summarise these PDF notes, including any important dates and actions supported by the excerpts.'));self.ask_pdf_button.hide()
        self.pdf_more_button=QToolButton();self.pdf_more_button.setText('More');self.pdf_more_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu=QMenu(self.pdf_more_button)
        self.pdf_summary_action=menu.addAction('Summarise notes',self.ask_pdf_button.click)
        menu.addAction('Edit title and context…',self.edit_pdf_button.click)
        details_action=menu.addAction('Document details');details_action.setCheckable(True);details_action.toggled.connect(self.pdf_details.setVisible)
        self.pdf_more_button.setMenu(menu)
        for button in (self.open_pdf_button,self.use_pdf_button,self.practice_pdf_button):actions.addWidget(button,1)
        actions.addWidget(self.pdf_more_button)
        for widget in (self.pdf_heading,self.pdf_context,self.pdf_state):layout.addWidget(widget)
        layout.addWidget(self.pdf_details)
        layout.addWidget(self.pdf_preview,1)
        layout.addLayout(actions)
        self.note_editor_stack.addWidget(self.pdf_page)

    def _mark_note_dirty(self,*_):
        if not self._loading_note and not self._document_id:self._note_dirty=True

    def _ensure_note_saved(self):
        if not self._note_dirty:return True
        choice=QMessageBox.question(self,'Unsaved note','Save your typed note before switching?',
            QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save)
        if choice==QMessageBox.StandardButton.Cancel:return False
        if choice==QMessageBox.StandardButton.Save:return self._save_note(False)
        self._note_dirty=False;return True

    def _refresh_notes(self,preserve_id=None):
        selected_id=preserve_id or ('pdf:'+self._document_id if self._document_id else self._note_id)
        self.note_list.blockSignals(True);self.note_list.clear();selected=None
        rows=[(note['id'],f"{note['title']} · {note['topic_name']}",f"Knowledge/{note['relative_path']}") for note in self.knowledge.list_notes()]
        rows += [('pdf:'+note['id'],f"PDF · {note['title']}\n{note['collection_label']} · {note['topic_name']}",note['relative_path']) for note in self.documents.list_notes()]
        for record_id,title,path in rows:
            item=QListWidgetItem(title);item.setData(Qt.ItemDataRole.UserRole,record_id);item.setToolTip(title+"\n"+path)
            self.note_list.addItem(item)
            if record_id==selected_id:selected=item
        if not rows:
            empty=QListWidgetItem('No notes yet.\nAdd a PDF or write a note.');empty.setFlags(Qt.ItemFlag.NoItemFlags);self.note_list.addItem(empty)
        if selected:self.note_list.setCurrentItem(selected)
        self.note_list.blockSignals(False)
        if selected and not self._note_dirty:self._load_selected_note(selected,None)

    def _load_selected_note(self,current,previous):
        if current is None:return
        record_id=current.data(Qt.ItemDataRole.UserRole)
        if not record_id:return
        if not self._ensure_note_saved():
            self.note_list.blockSignals(True);self.note_list.setCurrentItem(previous);self.note_list.blockSignals(False);return
        if str(record_id).startswith('pdf:'):
            try:self._show_pdf(str(record_id)[4:])
            except AmigoServiceError as exc:QMessageBox.warning(self,'PDF unavailable',str(exc))
            return
        try:note=self.knowledge.read_note(str(record_id))
        except AmigoServiceError as exc:QMessageBox.warning(self,'Note unavailable',str(exc));return
        self._loading_note=True;self._document_id=None;self._note_id=str(record_id)
        self.note_editor_stack.setCurrentIndex(0)
        self.note_title.setText(note['title']);self.note_topic.setCurrentText(note['topic_name']);self.note_content.setPlainText(note['content'])
        self._loading_note=False;self._note_dirty=False

    def _new_note(self):
        if not self._ensure_note_saved():return
        self._loading_note=True
        self.note_list.clearSelection();self._note_id=None;self._document_id=None;self.note_editor_stack.setCurrentIndex(0)
        self.note_title.setText('Untitled note');self.note_topic.setCurrentText('General');self.note_content.clear()
        self._loading_note=False;self._note_dirty=False;self.note_content.setFocus()

    def _save_note(self,refresh=True):
        if self._document_id:return False
        try:record=self.knowledge.save_note(self.note_title.text(),self.note_topic.currentText(),self.note_content.toPlainText(),self._note_id)
        except AmigoServiceError as exc:QMessageBox.warning(self,'Note not saved',str(exc));return False
        self._note_id=str(record['id']);self._note_dirty=False
        if refresh:
            self._loading_note=True;self._refresh_topics();self._loading_note=False;self._refresh_notes(self._note_id)
        self.material_status.setText(f"Saved Knowledge/{record['relative_path']} and updated local search.")
        return True

    def _import_pdf(self):
        if self.is_busy() or not self._ensure_note_saved():return
        source,_=QFileDialog.getOpenFileName(self,'Add PDF notes',str(Path.home()/'Downloads'),'PDF notes (*.pdf)')
        if not source:return
        dialog=PDFNoteDialog(self.documents,source=source,parent=self)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        self.add_pdf_button.setEnabled(False);self.material_status.setText('Copying PDF notes and indexing their text…')
        self._pdf_worker=PDFImportWorker(self.documents,source,dialog.values(),self)
        self._pdf_worker.imported.connect(self._pdf_imported);self._pdf_worker.failed.connect(self._pdf_failed)
        self._pdf_worker.finished.connect(self._pdf_finished);self._pdf_worker.start()

    def _pdf_imported(self,document):
        self._loading_note=True;self._refresh_topics();self._loading_note=False
        self._refresh_materials()
        # A user may have continued typing while indexing. Keep that draft visible.
        if self._note_dirty:
            self._refresh_notes();self.material_status.setText('PDF notes added. Your current draft is still open.');return
        self._refresh_notes('pdf:'+document['id']);self.tabs.setCurrentIndex(1)
        self.material_status.setText('PDF notes saved locally. The original file is unchanged.')

    def _pdf_failed(self,message):QMessageBox.warning(self,'PDF notes not added',message)
    def _pdf_finished(self):self.add_pdf_button.setEnabled(True);self._pdf_worker=None

    def _show_pdf(self,document_id):
        document=self.documents.get(document_id)
        self._document_id=document_id;self._note_id=None;self._note_dirty=False
        self.note_editor_stack.setCurrentWidget(self.pdf_page)
        self.pdf_heading.setText(document['title'])
        self.pdf_context.setText(f"{document['collection_label']} · {document['topic_name']}")
        self.pdf_details.setPlainText(document['title']+'\n'+document['relative_path']+'\n\n'+
                                     '\n'.join(value for value in (document['linked_context'],document['purpose']) if value))
        ready=document['index_status']=='indexed'
        self.pdf_state.setText('Ready · extracted text preview' if ready else 'Saved · readable text unavailable')
        self.pdf_summary_action.setEnabled(ready)
        self.pdf_preview.setPlainText(self.documents.preview(document_id))
        self.ask_pdf_button.setEnabled(ready);self.use_pdf_button.setEnabled(ready);self.practice_pdf_button.setEnabled(ready)

    def _open_pdf(self):
        if not self._document_id:return
        try:path=self.documents.material_path(self._document_id)
        except AmigoServiceError as exc:QMessageBox.warning(self,'PDF unavailable',str(exc));return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):QMessageBox.warning(self,'Cannot open PDF','Windows could not open this PDF. Choose a default PDF reader and try again.')

    def _edit_pdf(self):
        if not self._document_id:return
        dialog=PDFNoteDialog(self.documents,document=self.documents.get(self._document_id),parent=self)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        try:self.documents.update(self._document_id,**dialog.values())
        except AmigoServiceError as exc:QMessageBox.warning(self,'Context not saved',str(exc));return
        self._loading_note=True;self._refresh_topics();self._loading_note=False;self._refresh_notes('pdf:'+self._document_id)

    def _ask_pdf(self,prompt):
        if self._document_id:self.documentAskRequested.emit(self._document_id,prompt)

    def _practise_current_note(self):
        if not self._ensure_note_saved():return
        from .practice_ui import run_practice
        if self._document_id:
            document=self.documents.get(self._document_id)
            run_practice(self.database,self,knowledge=self.knowledge,topic_id=document['topic_id'],selected=('material',document['material_id']))
        elif self._note_id:
            note=self.knowledge.read_note(self._note_id)
            run_practice(self.database,self,knowledge=self.knowledge,topic_id=note['topic_id'],selected=('note',self._note_id))
        else:QMessageBox.information(self,'Choose saved notes','Save your typed note or choose a PDF, then start quiz or viva practice.')
