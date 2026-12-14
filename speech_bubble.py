"""An explicitly opaque, high-contrast, non-activating speech panel."""
import math
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPalette, QTextDocument, QTextOption, QAbstractTextDocumentLayout, QPainterPath, QPen
from PySide6.QtWidgets import QWidget
from bubble_layout import PANEL, TEXT, OUTER, INNER, ACCENT


class SpeechBubble(QWidget):
    PAD_X, PAD_Y = 25, 23
    TAIL = 13

    def __init__(self, text, font_size=16):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput |
                         Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        # Only the outside of the balloon is transparent.
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWindowOpacity(1.0)
        self.full_text = str(text)
        self.full_text = self.full_text[:320]+('…' if len(self.full_text)>320 else '')
        self.setAccessibleName(self.full_text)
        self.doc = QTextDocument(self)
        self.doc.setDocumentMargin(0)
        font = QFont('Segoe UI')
        font.setPixelSize(font_size)
        font.setWeight(QFont.Weight.Medium)
        self.doc.setDefaultFont(font)
        option = self.doc.defaultTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.doc.setDefaultTextOption(option)
        self.metrics = QFontMetrics(font)
        self._bounds = None
        self.anchor = (0,0)

    def fit_screen(self, width, height):
        bounds = (width, height)
        if self._bounds == bounds:
            return
        self._bounds = bounds
        max_w = max(1, width-16)
        max_h = max(1, height-16)
        natural = max((self.metrics.horizontalAdvance(line) for line in self.full_text.split('\n')), default=0)
        w = min(max_w, 400, max(150, natural+2*self.PAD_X))
        content_w = max(1, w-2*self.PAD_X)
        self.doc.setTextWidth(content_w)
        self.doc.setPlainText(self.full_text)
        # Rare small-screen case: preserve full text in the chat/history; fit the panel.
        if self.doc.size().height()+2*self.PAD_Y > max_h:
            lo, hi = 0, len(self.full_text)
            while lo < hi:
                mid = (lo+hi+1)//2
                self.doc.setPlainText(self.full_text[:mid].rstrip()+'…')
                if self.doc.size().height()+2*self.PAD_Y <= max_h:
                    lo = mid
                else:
                    hi = mid-1
            self.doc.setPlainText(self.full_text[:lo].rstrip()+'…')
        h = min(max_h, math.ceil(self.doc.size().height())+2*self.PAD_Y)
        self.setFixedSize(w,h)
        self.update()

    def set_anchor(self,x,y):
        new=(x,y)
        if self.anchor!=new:self.anchor=new;self.update()

    def paintEvent(self, event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r=QRectF(15,15,self.width()-30,self.height()-30)
        x,y=self.anchor; path=QPainterPath();path.addRoundedRect(r,12,12)
        tail=QPainterPath()
        if y>=self.height()-2 or y<=2:
            edge=r.bottom() if y>=self.height()-2 else r.top();base=max(r.left()+15,min(r.right()-15,x))
            tip=self.height()-2 if y>=self.height()-2 else 2
            tail.moveTo(base-8,edge-2 if tip>edge else edge+2);tail.lineTo(max(3,min(self.width()-3,x)),tip);tail.lineTo(base+8,edge-2 if tip>edge else edge+2)
        else:
            edge=r.right() if x>=self.width()/2 else r.left();base=max(r.top()+12,min(r.bottom()-12,y));tip=self.width()-2 if x>=self.width()/2 else 2
            tail.moveTo(edge-2 if tip>edge else edge+2,base-7);tail.lineTo(tip,max(3,min(self.height()-3,y)));tail.lineTo(edge-2 if tip>edge else edge+2,base+7)
        tail.closeSubpath();path=path.united(tail)
        p.setBrush(QColor(PANEL));p.setPen(QPen(QColor(OUTER),3));p.drawPath(path)
        p.setPen(QPen(QColor(INNER),1.2));p.drawPath(path)
        p.translate(self.PAD_X,self.PAD_Y)
        p.setClipRect(QRectF(0,0,max(0,self.width()-2*self.PAD_X),max(0,self.height()-2*self.PAD_Y)))
        context=QAbstractTextDocumentLayout.PaintContext();context.palette.setColor(QPalette.ColorRole.Text,QColor(TEXT))
        self.doc.documentLayout().draw(p,context);p.end()
