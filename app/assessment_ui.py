"""One-question practice cards, clear feedback and an accessible result review."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (QButtonGroup,QDialog,QFrame,QHBoxLayout,QLabel,QMessageBox,QPlainTextEdit,
    QProgressBar,QPushButton,QScrollArea,QSizePolicy,QStackedWidget,QVBoxLayout,QWidget)
from .theme import PRODUCT_STYLE

PRACTICE_STYLE=PRODUCT_STYLE+'''
QLabel#practiceTitle {font-family: 'Segoe UI';font-size:18pt;font-weight:700;color:#243E35;}
QLabel#questionText {font-size:12pt;font-weight:600;color:#253D39;}
QLabel#practiceScore {font-size:34pt;font-weight:700;color:#34584D;}
QLabel#practiceMuted {color:#657269;font-size:9pt;}
QPushButton#choiceOption {background:white;border:1px solid #CED8D0;border-radius:12px;padding:2px;text-align:left;}
QPushButton#choiceOption:hover {background:#F0F5EF;border-color:#7D9A89;}
QPushButton#choiceOption:checked {background:#E9F1E8;border:2px solid #527B65;}
QPushButton#choiceOption[feedback="correct"] {background:#E5F3E9;border:2px solid #39815A;}
QPushButton#choiceOption[feedback="incorrect"] {background:#FCF0EC;border:2px solid #B7745B;}
QPushButton#choiceOption:disabled {color:#253D39;}
QPushButton#choiceOption QLabel {color:#253D39;background:transparent;}
QLabel#practiceFeedback {background:#ECF4ED;border:1px solid #B6CEBB;border-radius:9px;padding:12px;color:#294F38;}
QLabel#practiceFeedback[review="true"] {background:#FFF5E6;border-color:#D8BC8C;color:#70542B;}
QFrame#answerReview {background:white;border:1px solid #D7DFD6;border-radius:12px;}
QProgressBar#practiceProgress {height:6px;min-height:6px;max-height:6px;border:0;background:#E5EBE2;border-radius:3px;}
QProgressBar#practiceProgress::chunk {background:#527B65;border-radius:3px;}
'''


def label(text='',name='',parent=None):
    result=QLabel(str(text),parent);result.setTextFormat(Qt.TextFormat.PlainText)
    result.setWordWrap(True);result.setMinimumWidth(0)
    if name:result.setObjectName(name)
    return result


def scroller(widget):
    scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);scroll.setWidget(widget)
    return scroll


class ChoiceButton(QPushButton):
    def __init__(self,text,parent=None):
        super().__init__(parent);self.setObjectName('choiceOption');self.setCheckable(True)
        self.setAccessibleName(text);self.setMinimumHeight(48)
        policy=QSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Minimum);policy.setHeightForWidth(True);self.setSizePolicy(policy)
        layout=QVBoxLayout(self);layout.setContentsMargins(14,10,14,10)
        self.caption=label(text);self.caption.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,True);layout.addWidget(self.caption)
    def heightForWidth(self,width):return max(48,self.layout().totalHeightForWidth(max(60,width)))
    def sizeHint(self):return QSize(320,self.heightForWidth(max(300,self.width())))
    def minimumSizeHint(self):return QSize(100,48)
    def feedback(self,value):
        self.setProperty('feedback',value);self.style().unpolish(self);self.style().polish(self);self.update()


from .document_widgets import ElidedDocumentLabel


class QuizTakeDialog(QDialog):
    def __init__(self,quiz,parent=None):
        super().__init__(parent);self.quiz=quiz;self.quiz_result=None;self.current=0;self.reviewing=False
        self.setWindowTitle('AMIGO · '+str(quiz['title']));self.setStyleSheet(PRACTICE_STYLE);self.resize(760,690)
        screen=self.screen().availableGeometry();self.resize(min(760,screen.width()-48),min(690,screen.height()-48))
        self._groups=[];self.checked=[False]*len(quiz['questions'])
        layout=QVBoxLayout(self);layout.setContentsMargins(22,18,22,18);layout.setSpacing(12)
        self.source_title=ElidedDocumentLabel();self.source_title.setObjectName('practiceTitle');self.source_title.setText(quiz['title']);self.source_title.setFixedHeight(40);layout.addWidget(self.source_title)
        kind=quiz.get('practice_kind') or (quiz['questions'][0].get('practice_kind') if quiz['questions'] else '')
        layout.addWidget(label('Source recall · practise the wording in your notes. This does not measure understanding.' if kind=='source_recall' else
                               ('Topic-matched OS concepts · answer explanations use reviewed background references, not invented PDF quotes.' if kind=='reviewed_topic' else 'Source quiz · questions and answer keys come from stated note facts. Each question is worth one point.' if kind=='source_facts' else 'Source practice · check the cited passage if an answer seems wrong. Each question is worth one point.' if kind=='source_reviewed' else 'AI concept check · review the supporting quote and reasoning. Each question is worth one point.' if kind=='concept_grounded' else 'Choose one answer, check it, then continue. Each question is worth one point.'),'practiceMuted'))
        self.progress_label=label();layout.addWidget(self.progress_label)
        self.progress=QProgressBar();self.progress.setObjectName('practiceProgress');self.progress.setTextVisible(False)
        self.progress.setRange(0,len(quiz['questions']));layout.addWidget(self.progress)
        self.pages=QStackedWidget();layout.addWidget(self.pages,1)
        question_body=QWidget();body_layout=QVBoxLayout(question_body);body_layout.setContentsMargins(0,0,0,0)
        self.question_stack=QStackedWidget();body_layout.addWidget(self.question_stack)
        for index,question in enumerate(quiz['questions']):
            page=QWidget();card=QVBoxLayout(page);card.setContentsMargins(0,0,0,0);card.setSpacing(10)
            card.addWidget(label(question['question'],'questionText'))
            group=QButtonGroup(page);group.setExclusive(True)
            for option_index,option in enumerate(question['options']):
                button=ChoiceButton(f"{chr(65+option_index)}   {option}",page);group.addButton(button,option_index);card.addWidget(button)
            group.buttonClicked.connect(self._selection_changed);self._groups.append(group);card.addStretch(1)
            self.question_stack.addWidget(page)
        self.feedback_label=label('','practiceFeedback');self.feedback_label.hide();body_layout.addWidget(self.feedback_label)
        self.source_button=QPushButton(f"Show sources · {len(quiz.get('sources',[]))}");self.source_button.setObjectName('quietAction');self.source_button.setCheckable(True)
        self.sources_label=label('\n'.join(str(value) for value in quiz.get('sources',[])),'practiceMuted');self.sources_label.hide()
        self.source_button.toggled.connect(self.sources_label.setVisible);body_layout.addWidget(self.source_button);body_layout.addWidget(self.sources_label)
        self.question_scroll=scroller(question_body);self.pages.addWidget(self.question_scroll)
        self.result_page=QWidget();self.result_layout=QVBoxLayout(self.result_page);self.pages.addWidget(self.result_page)
        self.result_label=label();self.result_label.hide()
        actions=QHBoxLayout();self.close_button=QPushButton('Leave practice');self.close_button.clicked.connect(self.reject)
        self.previous_button=QPushButton('← Previous');self.previous_button.clicked.connect(self._previous)
        self.results_button=QPushButton('Results');self.results_button.clicked.connect(self._show_result_page);self.results_button.hide()
        self.submit_button=QPushButton('Check answer');self.submit_button.setObjectName('primaryAction');self.submit_button.clicked.connect(self._validate_and_accept)
        actions.addWidget(self.close_button);actions.addStretch(1);actions.addWidget(self.results_button);actions.addWidget(self.previous_button);actions.addWidget(self.submit_button);layout.addLayout(actions)
        self._render()

    def _selection_changed(self,*_):
        if not self.checked[self.current]:self.submit_button.setText('Check answer')

    def _render(self):
        self.question_stack.setCurrentIndex(self.current);total=len(self._groups)
        self.progress_label.setText(f"{'Review' if self.reviewing else 'Question'} {self.current+1} of {total} · {sum(self.checked)} checked")
        self.progress.setValue(sum(self.checked));self.previous_button.setEnabled(self.current>0)
        checked=self.checked[self.current];question=self.quiz['questions'][self.current];group=self._groups[self.current]
        if question.get('practice_kind')=='source_reviewed':
            self.source_button.setText('Show supporting passage')
            self.sources_label.setText(question.get('source_reference','')+'\n\n'+question.get('support_quote',''))
        for button in group.buttons():
            button.setEnabled(not checked and not self.reviewing)
            key=group.id(button)
            state='correct' if checked and key==question['answer_index'] else 'incorrect' if checked and key==group.checkedId() else ''
            button.feedback(state)
        self.feedback_label.setVisible(checked)
        if checked:
            correct=group.checkedId()==question['answer_index'];self.feedback_label.setProperty('review',not correct)
            self.feedback_label.style().unpolish(self.feedback_label);self.feedback_label.style().polish(self.feedback_label)
            self.feedback_label.setText(('Correct · +1 point' if correct else 'Incorrect · 0 points')+'\n'+question['explanation'])
        self.submit_button.setText(('Back to results' if self.reviewing else 'See results') if checked and self.current==total-1 else 'Next question →' if checked else 'Check answer')
        self.question_scroll.verticalScrollBar().setValue(0)

    def _previous(self):
        if self.current>0:self.current-=1;self._render()

    def _validate_and_accept(self):
        if self.pages.currentWidget()==self.result_page:
            self.accept();return
        group=self._groups[self.current]
        if not self.checked[self.current]:
            if group.checkedId()<0:
                QMessageBox.information(self,'Choose an answer','Select one answer card before checking.');return
            self.checked[self.current]=True;self._render();return
        if self.current<len(self._groups)-1:self.current+=1;self._render();return
        if self.reviewing:self._show_result_page();return
        if any(group.checkedId()<0 for group in self._groups):return
        self.accept()

    def answers(self):return [group.checkedId() for group in self._groups]

    def show_result(self,result):
        self.quiz_result=result
        while self.result_layout.count():
            item=self.result_layout.takeAt(0)
            if item.widget():item.widget().deleteLater()
        score,total=result['score'],result['total']
        self.result_layout.addWidget(label(f'{score} / {total}','practiceScore'))
        self.result_layout.addWidget(label(f'{round(score/max(1,total)*100)}% correct · {total-score} to revisit\nOne point per correct answer. No negative marks.','questionText'))
        self.result_layout.addWidget(label('A practice score is one piece of evidence, not a mastery claim.','practiceMuted'))
        review=QWidget();cards=QVBoxLayout(review);cards.setContentsMargins(0,0,0,0)
        for i,(question,answer) in enumerate(zip(result.get('questions',self.quiz['questions']),result['answers'])):
            card=QFrame();card.setObjectName('answerReview');content=QVBoxLayout(card)
            content.addWidget(label(f"{'Correct' if answer==question['answer_index'] else 'Incorrect'} · Question {i+1}",'questionText'))
            content.addWidget(label(question['question']))
            chosen=question['options'][answer] if isinstance(answer,int) and 0<=answer<len(question['options']) else 'Not answered'
            content.addWidget(label('Your answer: '+chosen))
            if answer!=question['answer_index']:content.addWidget(label('Correct answer: '+question['options'][question['answer_index']]))
            content.addWidget(label(question['explanation'],'practiceMuted'));cards.addWidget(card)
        cards.addStretch(1);self.result_layout.addWidget(scroller(review),1)
        review_button=QPushButton('Review question cards');review_button.clicked.connect(self._review_cards);self.result_layout.addWidget(review_button)
        self._show_result_page()

    def _show_result_page(self):
        self.pages.setCurrentWidget(self.result_page);self.progress_label.setText('Practice complete · results saved');self.progress.setValue(len(self._groups))
        self.results_button.hide();self.previous_button.hide();self.close_button.hide();self.submit_button.setText('Done');self.submit_button.setEnabled(True)
    def _review_cards(self):
        self.reviewing=True;self.current=0;self.pages.setCurrentWidget(self.question_scroll);self.previous_button.show();self.results_button.show();self._render()


class VivaPracticeDialog(QDialog):
    def __init__(self,session,parent=None):
        super().__init__(parent);self.session=session;self.current=0
        self._responses=[{'answer':'','rating':None,'revealed':False} for _ in session['questions']]
        self.setWindowTitle('AMIGO · Viva practice');self.setStyleSheet(PRACTICE_STYLE);self.resize(760,710)
        screen=self.screen().availableGeometry();self.resize(min(760,screen.width()-48),min(710,screen.height()-48))
        layout=QVBoxLayout(self);layout.setContentsMargins(22,18,22,18)
        self.source_title=ElidedDocumentLabel();self.source_title.setObjectName('practiceTitle');self.source_title.setText(session['title']);self.source_title.setFixedHeight(40);layout.addWidget(self.source_title)
        layout.addWidget(label(session.get('header_hint') or 'Answer aloud or jot down your explanation. Compare with your notes, then choose your own review. No automatic marks.','practiceMuted'))
        self.progress_label=label();layout.addWidget(self.progress_label)
        self.progress=QProgressBar();self.progress.setObjectName('practiceProgress');self.progress.setTextVisible(False);self.progress.setRange(0,len(session['questions']));layout.addWidget(self.progress)
        body=QWidget();body_layout=QVBoxLayout(body);body_layout.setContentsMargins(0,0,0,0);body_layout.setSpacing(8);body_layout.setContentsMargins(0,0,0,0)
        self.question_label=QPlainTextEdit();self.question_label.setReadOnly(True);self.question_label.setMinimumHeight(100);self.question_label.setMaximumHeight(230);self.question_label.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth);self.question_label.setStyleSheet('font-size:11pt;font-weight:500;');self.focus_label=label();body_layout.addWidget(self.question_label);body_layout.addWidget(self.focus_label)
        self.response_edit=QPlainTextEdit();self.response_edit.setPlaceholderText('Your explanation (optional if you answer aloud)…');self.response_edit.setFixedHeight(90);body_layout.addWidget(self.response_edit)
        self.reveal_button=QPushButton(session.get('reveal_label') or 'Compare with my notes');self.reveal_button.clicked.connect(self._reveal);body_layout.addWidget(self.reveal_button)
        self.source_label=QPlainTextEdit();self.source_label.setReadOnly(True);self.source_label.setFixedHeight(150);self.source_label.setStyleSheet('background:#ECF4ED;color:#294F38;border:1px solid #B6CEBB;border-radius:8px;');body_layout.addWidget(self.source_label)
        ratings=QHBoxLayout();self.rating_group=QButtonGroup(self);self.rating_buttons={}
        for key,title in [('can_explain','I can explain this'),('needs_practice','I need practice')]:
            button=QPushButton(title);button.setCheckable(True);self.rating_group.addButton(button);self.rating_buttons[key]=button
            button.clicked.connect(lambda _checked=False,value=key:self._rate(value));ratings.addWidget(button)
        body_layout.addLayout(ratings);body_layout.addStretch(1);layout.addWidget(scroller(body),1)
        actions=QHBoxLayout();self.close_button=QPushButton('Leave practice');self.close_button.clicked.connect(self.reject)
        self.previous_button=QPushButton('← Previous');self.previous_button.clicked.connect(self._previous)
        self.skip_button=QPushButton('Skip for now');self.skip_button.clicked.connect(self._skip)
        self.next_button=QPushButton('Next question →');self.next_button.setObjectName('primaryAction');self.next_button.clicked.connect(self._next)
        for widget in (self.close_button,self.previous_button,self.skip_button,self.next_button):actions.addWidget(widget)
        layout.addLayout(actions);self._render()

    def _store(self):self._responses[self.current]['answer']=self.response_edit.toPlainText()[:6000]
    def _render(self):
        item=self.session['questions'][self.current];response=self._responses[self.current]
        self.progress_label.setText(f"{'Exam question' if self.session.get('practice_mode')=='paper' else 'Study question' if self.session.get('practice_mode')=='guided' else 'Viva question'} {self.current+1} of {len(self._responses)}")
        self.progress.setValue(sum(bool(r['rating']) for r in self._responses))
        self.question_label.setPlainText(item['question']);self.focus_label.setText(item['focus']);self.focus_label.setVisible(bool(item['focus']));self.response_edit.setPlainText(response['answer'])
        columns=max(25,(self.width()-90)//max(6,self.question_label.fontMetrics().averageCharWidth()))
        lines=sum(max(1,(len(line)+columns-1)//columns) for line in item['question'].splitlines())
        self.question_label.setFixedHeight(max(70,min(150,lines*self.question_label.fontMetrics().lineSpacing()+20)))
        self.source_label.setPlainText(item['support_label']+'\n'+item['support_quote']+'\n\n'+item['source_ref'])
        self.source_label.setVisible(response['revealed']);self.reveal_button.setVisible(not response['revealed'])
        self.rating_group.setExclusive(False)
        for key,button in self.rating_buttons.items():button.setEnabled(response['revealed']);button.setChecked(key==response['rating'])
        self.rating_group.setExclusive(True);self.previous_button.setEnabled(self.current>0)
        self.next_button.setEnabled(bool(response['rating']));self.next_button.setText(('Finish practice' if self.session.get('practice_mode') in {'paper','guided'} else 'Finish viva') if self.current==len(self._responses)-1 else 'Next question →')
    def _reveal(self):self._store();self._responses[self.current]['revealed']=True;self._render()
    def _rate(self,value):self._responses[self.current]['rating']=value;self.next_button.setEnabled(True)
    def _previous(self):
        self._store()
        if self.current>0:self.current-=1;self._render()
    def _skip(self):self._responses[self.current]['rating']='skipped';self._next()
    def _next(self):
        self._store()
        if not self._responses[self.current]['rating']:return
        if self.current<len(self._responses)-1:self.current+=1;self._render()
        elif all(r['rating'] for r in self._responses):self.accept()
    def responses(self):self._store();return [{key:r[key] for key in ('answer','rating')} for r in self._responses]
