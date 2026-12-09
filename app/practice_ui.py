"""Source selection, cancellable local generation, and full learning evidence views."""
import json
import threading
from datetime import datetime
from PySide6.QtCore import Qt,QThread,Signal,QTimer
from PySide6.QtWidgets import (QComboBox,QDialog,QDialogButtonBox,QFormLayout,QHBoxLayout,QLabel,QListWidget,
    QListWidgetItem,QMessageBox,QProgressBar,QPushButton,QSplitter,QTextBrowser,QVBoxLayout,QWidget)
from .assessment_ui import QuizTakeDialog,VivaPracticeDialog,PRACTICE_STYLE,label
from .domain import AmigoServiceError
from .features import LearningService
from .practice import PracticeService
from .semantic_quiz import prepare_questions,cached_questions,save_session
from .quiz_client import OllamaQuizClient
from .study_cards import StudyCardsService



class PracticeGenerationWorker(QThread):
    created=Signal(object);failed=Signal(str);status_changed=Signal(str)
    def __init__(self,service,source,parent=None):
        super().__init__(parent);self.service=service;self.source=source;self.cancel_event=threading.Event()
        self.client=OllamaQuizClient(self.cancel_event.is_set)
    def stop(self):
        self.cancel_event.set()
        response=self.client.response
        if response is not None:
            def close():
                try:response.close()
                except Exception:pass
            threading.Thread(target=close,daemon=True).start()
    def run(self):
        try:
            if self.cancel_event.is_set():return
            if self.source['profile']['kind']=='question_sheet':
                raise AmigoServiceError('This source supplies questions rather than worked answers. Choose original exam practice or topic concepts.')
            questions=prepare_questions(self.source,self.client,self.cancel_event.is_set,self.status_changed.emit)
            if not questions or self.cancel_event.is_set():return
            for question in questions:question['generation_model']=self.client.model
            quiz=save_session(self.service,self.source,questions)
            if not self.cancel_event.is_set():self.created.emit(quiz)
        except Exception as exc:
            if not self.cancel_event.is_set():self.failed.emit('Practice preparation could not finish. '+str(exc))


class StudySessionWorker(PracticeGenerationWorker):
    def __init__(self,service,source,count=6,parent=None):
        super().__init__(service,source,parent);self.count=count
        self.client=OllamaQuizClient(self.cancel_event.is_set,max_tokens=900,include_schema=False)
    def run(self):
        try:
            session=StudyCardsService(self.service.db).prepare(self.source,self.client,self.count,self.cancel_event.is_set,self.status_changed.emit)
            if session and not self.cancel_event.is_set():self.created.emit(session)
        except Exception as exc:
            if not self.cancel_event.is_set():self.failed.emit('Study preparation could not finish. '+str(exc))


class GenerationDialog(QDialog):
    def __init__(self,service,source,parent=None,*,guided=False,count=6):
        super().__init__(parent);self.setWindowTitle('Preparing source practice');self.setStyleSheet(PRACTICE_STYLE)
        self.resize(470,230);self.quiz=None;self.error='';self.running=True;self.cancelled=False
        layout=QVBoxLayout(self);layout.addWidget(label('Preparing useful questions','practiceTitle'))
        self.status=label(f'Preparing {count} short-answer questions with a single local AI request. Answers are compared with source passages and self-reviewed.' if guided else 'Multiple-choice checks use extra AI review and take longer. Up to three questions will be prepared.');layout.addWidget(self.status)
        self.progress=QProgressBar();self.progress.setRange(0,0);layout.addWidget(self.progress)
        self.cancel_button=QPushButton('Cancel generation');self.cancel_button.clicked.connect(self.reject);layout.addWidget(self.cancel_button)
        self.worker=StudySessionWorker(service,source,count,self) if guided else PracticeGenerationWorker(service,source,self)
        self.worker.status_changed.connect(self.status.setText);self.worker.created.connect(self._ready);self.worker.failed.connect(self._failed);self.worker.finished.connect(self._finished)
        self.worker.start()
    def _ready(self,quiz):self.quiz=quiz
    def _failed(self,message):self.error=message
    def _finished(self):
        self.running=False
        if self.quiz and not self.cancelled:self.accept()
        else:super().reject()
    def reject(self):
        if self.running:
            self.cancelled=True;self.worker.stop();self.status.setText('Stopping generation… Your notes and previous results are safe.');self.cancel_button.setEnabled(False)
        else:super().reject()
    def closeEvent(self,event):
        if self.running:self.reject();event.ignore()
        else:event.accept()


class PracticeSetupDialog(QDialog):
    def __init__(self,service,topic_id=None,selected=None,mode='facts',parent=None):
        super().__init__(parent);self.service=service;self.topic_id=topic_id;self.requested_mode=mode
        self.setWindowTitle('Practise from your notes');self.setStyleSheet(PRACTICE_STYLE);self.resize(600,480)
        layout=QVBoxLayout(self);layout.addWidget(label('Practice that follows your source','practiceTitle'))
        layout.addWidget(label('Choose the document and focus. Question sheets keep their complete prompts; explanations can support source-based quizzes.','practiceMuted'))
        form=QFormLayout();self.source_combo=QComboBox();self.source_combo.setMinimumContentsLength(24)
        self.source_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        if topic_id:
            with service.db.connection() as connection:row=connection.execute('SELECT name FROM topics WHERE id=?',(topic_id,)).fetchone()
            if row:self.source_combo.addItem('All sources for '+row['name'],('topic',topic_id))
        for item in service.choices(topic_id):self.source_combo.addItem(item['label'],(item['kind'],item['id']))
        if selected:
            for index in range(self.source_combo.count()):
                if self.source_combo.itemData(index)==selected:self.source_combo.setCurrentIndex(index);break
        self.source_summary=label('','practiceMuted');layout.addWidget(self.source_summary)
        self.mode_combo=QComboBox();self.focus_combo=QComboBox();self.count_combo=QComboBox()
        for count in (3,5,6,8):self.count_combo.addItem('Up to '+str(count)+' questions',count)
        self.count_combo.setCurrentIndex(2)
        form.addRow('Source',self.source_combo);form.addRow('Practice style',self.mode_combo)
        form.addRow('Focus topic',self.focus_combo);form.addRow('Session length',self.count_combo);layout.addLayout(form)
        self.description=label();layout.addWidget(self.description)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel);self.start_button=buttons.addButton('Start practice',QDialogButtonBox.ButtonRole.AcceptRole)
        self.start_button.clicked.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
        self.mode_combo.currentIndexChanged.connect(self._mode_changed);self.source_combo.currentIndexChanged.connect(self._source_changed)
        self._source_changed()

    def _source_changed(self,*_):
        previous=self.mode_combo.currentData() or self.requested_mode;self._source_error=''
        self.mode_combo.blockSignals(True);self.mode_combo.clear();self.focus_combo.clear();self.focus_combo.addItem('All covered topics',None)
        self.task_source_hint=False
        try:
            chosen=self.source_combo.currentData()
            if not chosen:raise AmigoServiceError('Save or import readable notes first.')
            source=self.service.source(*chosen,self.topic_id);profile=source['profile'];paper=profile['kind']=='question_sheet'
            self.task_source_hint=paper
            for topic in profile['topics']:self.focus_combo.addItem(topic['title'],topic['key'])
            titles=', '.join(topic['title'] for topic in profile['topics'])
            self.source_summary.setText(profile['summary']+('\nCovered topics: '+titles if titles else ''))
            if profile['topics']:self.mode_combo.addItem('Reviewed OS concept questions','topics')
            if profile['questions']:self.mode_combo.addItem('Original exam questions · written practice','paper')
            if not paper:
                self.mode_combo.addItem('AI study session · short answers (recommended)','guided')
                prepared=StudyCardsService(self.service.db).cached(source)
                if prepared:self.mode_combo.addItem('Continue prepared study session ('+str(len(prepared['questions']))+' questions)','guided_cached')
                self.mode_combo.addItem('Multiple-choice AI check · slower','concept')
                saved=cached_questions(self.service,source)
                if saved:self.mode_combo.addItem('Earlier multiple-choice set ('+str(len(saved))+' questions)','cached')
            self.mode_combo.addItem('Viva · topic-focused, self-review','viva')
            available=[self.mode_combo.itemData(i) for i in range(self.mode_combo.count())]
            if paper and previous in {'facts','recall','concept','guided','guided_cached'}:preferred='paper'
            elif previous in available:preferred=previous
            else:preferred='paper' if paper else 'guided_cached' if 'guided_cached' in available else 'guided' if 'guided' in available else 'viva'
            self.mode_combo.setCurrentIndex(max(0,self.mode_combo.findData(preferred)))
        except (AmigoServiceError,OSError) as exc:
            self._source_error=str(exc);self.source_summary.setText(str(exc))
        self.mode_combo.blockSignals(False);self.start_button.setEnabled(bool(self.mode_combo.count()));self._mode_changed()

    def _mode_changed(self,*_):
        mode=self.mode_combo.currentData();self.count_combo.setEnabled(mode!='concept')
        all_index=self.count_combo.findData(50)
        if mode=='paper' and all_index<0:self.count_combo.addItem('All matched questions (up to 50)',50)
        elif mode!='paper' and all_index>=0:self.count_combo.removeItem(all_index)
        self.focus_combo.setEnabled(mode in {'topics','paper','viva'} and self.focus_combo.count()>1)
        descriptions={
            'topics':'Questions target concepts named in this source. Answers use the built-in reviewed OS reference pack, with explanations and reference links. They are not invented quotations from your PDF.',
            'paper':'Practise the actual complete questions from your source, including tables or numerical givens. Type an answer and self-review. The app does not invent a worked answer or an automatic mark.',
            'viva':'Answer a topic-focused question aloud or in writing, then reveal answer points or the source context and self-review. Reviewed background points are labelled separately from PDF content.',
            'guided':'One AI request prepares short-answer questions from selected passages. Answer, reveal the source and self-review. This avoids per-question model grading and extra verification requests.',
            'guided_cached':'Continue questions already prepared from this source. This reuses saved questions; it does not generate new ones.',
            'cached':'An older saved multiple-choice set. This reuses questions rather than creating fresh questions.',
            'concept':'Prepare up to three questions with your local model, then review them in a separate pass with a hidden answer key. Questions with overlapping choices are retried once. Accepted questions are saved for instant reuse. AI review can still miss mistakes.'}
        self.description.setText(descriptions.get(mode,self._source_error))


def run_practice(database,parent=None,*,knowledge=None,topic_id=None,selected=None,mode='facts'):
    window=parent.window() if parent is not None else None
    stop=getattr(window,'_stop_wake_listener',None)
    resume=getattr(window,'_start_wake_listener',None)
    if callable(stop):stop()
    try:return _run_practice(database,parent,knowledge=knowledge,topic_id=topic_id,selected=selected,mode=mode)
    finally:
        if callable(resume):QTimer.singleShot(200,resume)


def _run_practice(database,parent=None,*,knowledge=None,topic_id=None,selected=None,mode='facts'):
    service=PracticeService(database,knowledge);setup=PracticeSetupDialog(service,topic_id,selected,mode,parent)
    if setup.exec()!=QDialog.DialogCode.Accepted:return None
    try:
        kind,record_id=setup.source_combo.currentData();source=service.source(kind,record_id,topic_id)
        mode=setup.mode_combo.currentData();count=setup.count_combo.currentData();focus=setup.focus_combo.currentData() if setup.focus_combo.isEnabled() else None
        if mode in {'guided','guided_cached'}:
            session=StudyCardsService(database).cached(source,count) if mode=='guided_cached' else None
            if session is None:
                generation=GenerationDialog(service,source,parent,guided=True,count=count)
                if generation.exec()!=QDialog.DialogCode.Accepted:
                    if generation.error:QMessageBox.information(parent,'Study preparation',generation.error)
                    return None
                session=generation.quiz
            dialog=VivaPracticeDialog(session,parent)
            if dialog.exec()!=QDialog.DialogCode.Accepted:return None
            result=service.save_viva(session,dialog.responses())
            QMessageBox.information(parent,'Study self-review saved',result['summary']);return source['topic_id']
        if mode in {'viva','paper'}:
            session=service.paper(source,count,focus) if mode=='paper' else service.viva(source,count,focus);dialog=VivaPracticeDialog(session,parent)
            if dialog.exec()!=QDialog.DialogCode.Accepted:return None
            result=service.save_viva(session,dialog.responses())
            QMessageBox.information(parent,'Viva practice saved',result['summary']);return source['topic_id']
        if mode=='concept':
            generation=GenerationDialog(service,source,parent)
            if generation.exec()!=QDialog.DialogCode.Accepted:
                if generation.error:QMessageBox.information(parent,'Try another practice style',generation.error)
                return None
            quiz=generation.quiz
        elif mode=='topics':quiz=service.concepts(source,count,focus)
        else:
            saved=cached_questions(service,source)
            if not saved:raise AmigoServiceError('These notes changed. Prepare a new source quiz first.')
            quiz=save_session(service,source,saved,count)
        dialog=QuizTakeDialog(quiz,parent)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return None
        result=LearningService(database).record_attempt(quiz['id'],dialog.answers())
        dialog.show_result(result);dialog.exec();return source['topic_id']
    except (AmigoServiceError,ValueError,OSError) as exc:
        QMessageBox.information(parent,'Practice unavailable',str(exc));return None


def evidence_title(row):
    try:date=datetime.fromisoformat(row['created_at']).astimezone().strftime('%d %b · %H:%M')
    except (ValueError,TypeError):date=str(row['created_at'])[:16]
    score=f" · {round(row['score']*100)}%" if row.get('score') is not None else ''
    kind='Guided study self-review' if row['summary'].startswith('Guided study self-review:') else 'Exam self-review' if row['summary'].startswith('Exam practice self-review:') else 'Viva self-review' if row['summary'].startswith('Viva self-review:') else row['evidence_type'].replace('_',' ').title()
    return f"{date} · {kind}{score}\n{row['summary'][:110]}"


class EvidenceBrowser(QWidget):
    def __init__(self,database,parent=None,*,compact=False):
        super().__init__(parent);self.database=database;self.topic_id=None;self.rows=[];self.compact=compact
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0)
        self.splitter=QSplitter(Qt.Orientation.Vertical);self.splitter.setChildrenCollapsible(False)
        self.list=QListWidget();self.list.setWordWrap(True);self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.list.setMinimumHeight(100)
        self.detail=QTextBrowser();self.detail.setOpenExternalLinks(False);self.detail.setMinimumHeight(120)
        self.splitter.addWidget(self.list);self.splitter.addWidget(self.detail);self.splitter.setStretchFactor(0,2);self.splitter.setStretchFactor(1,3)
        layout.addWidget(self.splitter,1);self.more=QPushButton('Load older evidence');self.more.clicked.connect(self._more);layout.addWidget(self.more)
        self.list.currentRowChanged.connect(self._show)
        if compact:
            self.detail.hide();self.list.setMinimumHeight(60)
            self.list.setToolTip('Double-click an entry to read its full details, or use Open full history.')
            self.list.itemDoubleClicked.connect(self._open_full)
    def _open_full(self,*_):
        if self.topic_id:
            item=self.list.currentItem()
            selected=item.data(Qt.ItemDataRole.UserRole) if item else None
            EvidenceHistoryDialog(self.database,self.topic_id,self,selected_id=selected).exec()
    def load(self,topic_id):
        self.topic_id=topic_id;self.rows=[];self.list.clear();self.detail.clear();self._more()
    def _more(self):
        if not self.topic_id:self.more.hide();return
        rows=LearningService(self.database).evidence(self.topic_id,limit=50,offset=len(self.rows))
        self.rows.extend(rows)
        for row in rows:
            item=QListWidgetItem(evidence_title(row));item.setData(Qt.ItemDataRole.UserRole,row['id']);item.setToolTip('Select to read the full evidence and saved answers.');self.list.addItem(item)
        self.more.setVisible(len(rows)==50)
        if self.rows and self.list.currentRow()<0:self.list.setCurrentRow(0)
        if not self.rows:self.detail.setPlainText('No evidence yet. Add a reflection or finish a practice session.')
    def _show(self,index):
        if 0<=index<len(self.rows):self.detail.setPlainText(PracticeService(self.database).evidence_detail(self.rows[index]))


class EvidenceHistoryDialog(QDialog):
    def __init__(self,database,topic_id,parent=None,selected_id=None):
        super().__init__(parent);self.setWindowTitle('AMIGO · Evidence history');self.setStyleSheet(PRACTICE_STYLE);self.resize(900,700)
        screen=self.screen().availableGeometry();self.resize(min(900,screen.width()-48),min(700,screen.height()-48))
        layout=QVBoxLayout(self);layout.addWidget(label('Your evidence, with room to read','practiceTitle'))
        layout.addWidget(label('Select a record to read its full reflection, quiz answers or viva self-review. Drag the divider to adjust the space.','practiceMuted'))
        self.browser=EvidenceBrowser(database);self.browser.load(topic_id);layout.addWidget(self.browser,1)
        if selected_id:
            index=next((i for i,row in enumerate(self.browser.rows) if row['id']==selected_id),None)
            if index is not None:self.browser.list.setCurrentRow(index)
        done=QPushButton('Done');done.clicked.connect(self.accept);layout.addWidget(done)
