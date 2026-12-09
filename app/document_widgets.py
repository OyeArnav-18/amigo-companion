"""Bounded document titles and a two-line library list, independent of filename length."""
from PySide6.QtCore import Qt,QSize
from PySide6.QtGui import QPalette,QColor
from PySide6.QtWidgets import QLabel,QStyledItemDelegate,QStyle,QStyleOptionViewItem,QSizePolicy


class ElidedDocumentLabel(QLabel):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.full_text='';self.setMinimumWidth(0);self.setTextFormat(Qt.TextFormat.PlainText);self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
    def setText(self,text):
        self.full_text=str(text);self.setToolTip(self.full_text);self.setAccessibleName(self.full_text);self._fit()
    def resizeEvent(self,event):
        super().resizeEvent(event);self._fit()
    def _fit(self):super().setText(self.fontMetrics().elidedText(self.full_text,Qt.TextElideMode.ElideRight,max(40,self.width()-4)))


class NoteListDelegate(QStyledItemDelegate):
    def sizeHint(self,option,index):return QSize(150,66)
    def paint(self,painter,option,index):
        opt=QStyleOptionViewItem(option);self.initStyleOption(opt,index)
        lines=str(index.data(Qt.ItemDataRole.DisplayRole) or opt.text).splitlines();lines=lines or [''];opt.text=''
        style=opt.widget.style() if opt.widget else None
        if style:style.drawControl(QStyle.ControlElement.CE_ItemViewItem,opt,painter,opt.widget)
        painter.save();painter.setFont(opt.font)
        selected=bool(opt.state & QStyle.StateFlag.State_Selected)
        color=QColor('#253D39') if selected else opt.palette.color(QPalette.ColorRole.Text)
        painter.setPen(color);rect=opt.rect.adjusted(10,8,-10,-8)
        painter.drawText(rect.left(),rect.top()+opt.fontMetrics.ascent()+2,opt.fontMetrics.elidedText(lines[0],Qt.TextElideMode.ElideRight,rect.width()))
        if len(lines)>1:
            if not selected:painter.setPen(opt.palette.color(QPalette.ColorRole.PlaceholderText))
            painter.drawText(rect.left(),rect.bottom()-2,opt.fontMetrics.elidedText(lines[1],Qt.TextElideMode.ElideRight,rect.width()))
        painter.restore()
