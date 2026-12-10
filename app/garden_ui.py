"""A scalable, clickable garden. Animation never writes progress or evidence."""
from __future__ import annotations

import math
from datetime import datetime

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, Signal, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QSizePolicy, QSplitter,
    QToolTip, QVBoxLayout, QWidget)

from .document_widgets import ElidedDocumentLabel, NoteListDelegate
from .garden import GardenService, record_label
from .theme import PRODUCT_STYLE


class GardenCanvas(QWidget):
    plantActivated = Signal(str)
    leafActivated = Signal(str)

    def __init__(self, parent=None, *, preview=False):
        super().__init__(parent)
        self.preview = preview
        self.plants = []
        self.records = []
        self.plant_regions = []
        self.leaf_regions = []
        self._reveal = 1.0
        self._pulse = 0.0
        self.selected_key = None
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(76 if preview else 205)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName('Your growth garden')
        self.setAccessibleDescription('Click a plant to open its history. In the larger view, click a leaf to read its saved record. The same records are available in the history list.')
        self.grow_animation = QVariantAnimation(self)
        self.grow_animation.setDuration(580)
        self.grow_animation.setStartValue(.25)
        self.grow_animation.setEndValue(1.0)
        self.grow_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.grow_animation.valueChanged.connect(self._grow)
        self.pulse_animation = QVariantAnimation(self)
        self.pulse_animation.setDuration(500)
        self.pulse_animation.setStartValue(0.0)
        self.pulse_animation.setEndValue(1.0)
        self.pulse_animation.valueChanged.connect(self._pulse_frame)

    def _grow(self, value):
        self._reveal = float(value)
        self.update()

    def _pulse_frame(self, value):
        self._pulse = math.sin(float(value)*math.pi)
        self.update()

    def set_plants(self, plants, records=()):
        self.plants = list(plants)
        self.records = list(records)
        self.setAccessibleName('Garden: ' + ', '.join(str(p['title']) for p in self.plants))
        self.update()

    def animate_growth(self):
        self.grow_animation.stop()
        self.grow_animation.start()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor('#E8F0E4'))
        self.plant_regions = []
        self.leaf_regions = []
        visible = self.plants[:2 if self.width()<360 else 3] if self.preview else self.plants
        if not visible:
            painter.end()
            return
        width = self.width()/len(visible)
        for index, plant in enumerate(visible):
            rect = QRectF(index*width, 0, width, self.height())
            self.plant_regions.append((rect, str(plant['id'])))
            label_height = 20 if self.preview else 25
            scale = min((rect.width()-12)/200, (rect.height()-label_height)/220)
            cx, base = rect.center().x(), rect.bottom()-label_height-13*scale
            painter.save()
            painter.translate(cx, base)
            painter.scale(scale, scale)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor('#D3E0CD'))
            painter.drawEllipse(QRectF(-76, -8, 152, 25))
            pot = QPainterPath()
            pot.moveTo(-28, -1); pot.lineTo(-21, 26); pot.quadTo(0, 32, 21, 26); pot.lineTo(28, -1); pot.closeSubpath()
            painter.setBrush(QColor('#BD8567')); painter.drawPath(pot)
            painter.setBrush(QColor('#DDAA87')); painter.drawRoundedRect(QRectF(-32,-7,64,13),4,4)
            painter.setBrush(QColor('#71523D')); painter.drawEllipse(QRectF(-26,-7,52,9))
            painter.save()
            reveal = self._reveal if not self.preview else 1.0
            painter.scale(1.0 + .025*self._pulse, reveal)
            stage = int(plant['stage'])
            if stage:
                green = '#718B70' if plant['status']=='paused' else '#407653'
                painter.setPen(QPen(QColor(green),5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
                stem = QPainterPath(QPointF(0,-8))
                stem.cubicTo(-9,-66,11,-119,0,-185)
                painter.drawPath(stem)
                positions = [(-48,-61),(48,-88),(-53,-119),(43,-144),(-23,-168),(24,-184),(-76,-91),(72,-120)]
                leaf_count = min(8, max(2, int(plant['total']))) if self.preview else min(8,len(self.records))
                for leaf_index, (x,y) in enumerate(positions[:leaf_count]):
                    painter.setPen(QPen(QColor(green),2.5))
                    painter.drawLine(QPointF(0,y+23), QPointF(x,y))
                    record = self.records[leaf_index] if not self.preview and leaf_index<len(self.records) else None
                    selected = bool(record and record['key']==self.selected_key)
                    painter.save(); painter.translate(x,y); painter.rotate(-24 if x<0 else 24)
                    leaf = QPainterPath(QPointF(-20,0))
                    leaf.cubicTo(-8,-23,17,-21,23,0); leaf.cubicTo(9,20,-9,20,-20,0)
                    painter.setPen(QPen(QColor('#DAAF54' if selected else green),3 if selected else 1))
                    painter.setBrush(QColor('#BBD399' if leaf_index%2 else '#6EA178'))
                    painter.drawPath(leaf)
                    painter.setPen(QPen(QColor('#48744D'),1));painter.drawLine(QPointF(-14,0),QPointF(14,0))
                    if record:
                        path = painter.transform().map(leaf)
                        self.leaf_regions.append((path,record))
                    painter.restore()
            else:
                painter.setPen(Qt.PenStyle.NoPen); painter.setBrush(QColor('#A3774B'))
                painter.drawEllipse(QRectF(-8,-14,16,10))
            painter.restore(); painter.restore()
            painter.setPen(QColor('#314E38'))
            metrics = painter.fontMetrics()
            title = str(plant['title']) if self.preview else f"{plant['total']} saved record{'s' if plant['total']!=1 else ''}"
            text = metrics.elidedText(title,Qt.TextElideMode.ElideRight,max(20,int(rect.width()-12)))
            painter.drawText(QRectF(rect.left()+6,rect.bottom()-label_height,rect.width()-12,label_height),Qt.AlignmentFlag.AlignCenter,text)
        painter.end()

    def mousePressEvent(self, event):
        if event.button()!=Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        for region, record in reversed(self.leaf_regions):
            if region.contains(event.position()):
                self.selected_key=record['key'];self.pulse_animation.start();self.leafActivated.emit(record['key']);return
        for rect, goal_id in self.plant_regions:
            if rect.contains(event.position()):
                self.pulse_animation.start();self.plantActivated.emit(goal_id);return

    def mouseMoveEvent(self,event):
        for region,record in self.leaf_regions:
            if region.contains(event.position()):
                QToolTip.showText(event.globalPosition().toPoint(),record_label(record)+' · '+record['title'],self);return
        for rect,goal_id in self.plant_regions:
            if rect.contains(event.position()):
                plant=next(p for p in self.plants if str(p['id'])==goal_id)
                QToolTip.showText(event.globalPosition().toPoint(),str(plant['title'])+' · Click to explore saved work',self);return

    def keyPressEvent(self,event):
        if event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter,Qt.Key.Key_Space) and self.plants:
            self.plantActivated.emit(str(self.plants[0]['id']))
        else:super().keyPressEvent(event)


class GardenDialog(QDialog):
    def __init__(self,database,parent=None,goal_id=''):
        super().__init__(parent)
        self.service=GardenService(database)
        self.setWindowTitle('AMIGO · Your garden')
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint,True)
        self.setStyleSheet(PRODUCT_STYLE)
        screen=self.screen().availableGeometry()
        self.resize(min(840,screen.width()-40),min(740,screen.height()-40))
        self.setMinimumSize(min(590,screen.width()-40),min(540,screen.height()-40))
        root=QVBoxLayout(self);root.setContentsMargins(18,14,18,14);root.setSpacing(8)
        header=QHBoxLayout();title=QLabel('Your garden');title.setObjectName('pageTitle');header.addWidget(title,1)
        self.plant_choice=QComboBox();self.plant_choice.setMinimumContentsLength(18)
        self.plant_choice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.plants=self.service.plants()
        for plant in self.plants:self.plant_choice.addItem(plant['title'],plant['id'])
        header.addWidget(self.plant_choice);root.addLayout(header)
        hint=QLabel('Click a leaf to revisit your work. Growth reflects saved effort; it does not declare mastery.')
        hint.setObjectName('metaText');hint.setWordWrap(True);root.addWidget(hint)
        self.selected_title=ElidedDocumentLabel();self.selected_title.setFixedHeight(26);root.addWidget(self.selected_title)
        self.summary_label=QLabel();self.summary_label.setWordWrap(True);self.summary_label.setObjectName('metaText');root.addWidget(self.summary_label)
        self.canvas=GardenCanvas();self.canvas.setMaximumHeight(250);root.addWidget(self.canvas,2)
        self.canvas.leafActivated.connect(self._select_record)
        self.canvas.plantActivated.connect(lambda _goal:self.canvas.animate_growth())
        body=QSplitter(Qt.Orientation.Horizontal);body.setChildrenCollapsible(False)
        self.history_list=QListWidget();self.history_list.setMinimumWidth(140)
        self.history_list.setItemDelegate(NoteListDelegate(self.history_list));self.history_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.detail=QPlainTextEdit();self.detail.setReadOnly(True);self.detail.setMinimumWidth(180)
        self.detail.setPlaceholderText('Choose a leaf or a history record to read its details.')
        body.addWidget(self.history_list);body.addWidget(self.detail);body.setSizes([300,450]);root.addWidget(body,3)
        footer=QHBoxLayout();self.more_button=QPushButton('Load older records');self.more_button.clicked.connect(self._load_more);footer.addWidget(self.more_button)
        self.history_hint=QLabel();self.history_hint.setObjectName('footnote');self.history_hint.setWordWrap(True);footer.addWidget(self.history_hint,1)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close);buttons.rejected.connect(self.reject);footer.addWidget(buttons);root.addLayout(footer)
        self.history_list.currentItemChanged.connect(self._show_record)
        self.plant_choice.currentIndexChanged.connect(self._change_plant)
        self.plant_choice.setCurrentIndex(max(0,self.plant_choice.findData(goal_id)))
        self._change_plant()

    def _change_plant(self,*_args):
        self.goal_id=str(self.plant_choice.currentData() or '')
        plant=next(p for p in self.plants if p['id']==self.goal_id)
        self.selected_title.setText(plant['title'])
        activity=f"{plant['activities']} "+('activity' if plant['activities']==1 else 'activities')
        milestone=f"{plant['milestones']} completed "+('milestone' if plant['milestones']==1 else 'milestones')
        learning=f"{plant['learning']} study "+('record' if plant['learning']==1 else 'records')
        self.summary_label.setText(' · '.join((activity,milestone,learning)))
        self.records=[];self.history_list.clear();self.detail.clear();self._load_more()
        self.canvas.selected_key=None
        self.canvas.set_plants([plant],self.records[:8]);self.canvas.animate_growth()

    def _load_more(self):
        rows=self.service.history(self.goal_id,offset=len(self.records))
        self.records.extend(rows)
        for record in rows:
            stamp=self._stamp(record['recorded_at'])
            item=QListWidgetItem(record['title']+'\n'+record_label(record)+' · '+stamp)
            item.setData(Qt.ItemDataRole.UserRole,record)
            item.setToolTip(record['title']);self.history_list.addItem(item)
        plant=next(p for p in self.plants if p['id']==self.goal_id)
        self.more_button.setVisible(len(self.records)<plant['total'])
        self.history_hint.setText(f"{len(self.records)} of {plant['total']} records · newest eight shown as leaves" if self.records else 'No work linked here yet. Choose All your work to see other saved records.')
        if self.records and not self.history_list.currentItem():self.history_list.setCurrentRow(0)

    @staticmethod
    def _stamp(value):
        try:return datetime.fromisoformat(str(value)).astimezone().strftime('%d %b %Y, %H:%M')
        except ValueError:return str(value)

    def _select_record(self,key):
        for index in range(self.history_list.count()):
            item=self.history_list.item(index)
            if item.data(Qt.ItemDataRole.UserRole)['key']==key:self.history_list.setCurrentItem(item);self.history_list.scrollToItem(item);self._show_record(item);return

    def _show_record(self,current,*_args):
        if not current:return
        record=current.data(Qt.ItemDataRole.UserRole)
        self.canvas.selected_key=record['key'];self.canvas.update()
        lines=[record['title'],record_label(record),self._stamp(record['recorded_at'])]
        if record['minutes']:lines.append(f"Duration: {record['minutes']} minutes")
        lines+=['',record['detail'] or 'This activity was recorded without an additional reflection.']
        if record['kind']=='learning':lines+=['','Study evidence and self-reviews describe recorded practice; they do not automatically prove understanding.']
        self.detail.setPlainText('\n'.join(lines))
