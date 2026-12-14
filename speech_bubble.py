"""An explicitly opaque, high-contrast, non-activating speech panel."""
import math
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPalette, QTextDocument, QTextOption, QAbstractTextDocumentLayout
from PySide6.QtWidgets import QWidget
from bubble_layout import PANEL, TEXT, OUTER, INNER, ACCENT


class SpeechBubble(QWidget):
    PAD_X, PAD_Y = 15, 11

    def __init__(self, text, font_size=16):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput |
                         Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        # Do not enable WA_TranslucentBackground: the whole panel must be opaque.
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

    def paintEvent(self, event):
        p = QPainter(self)
        r = self.rect()
        # White outer edge on dark backgrounds, dark inner edge on light ones.
        p.fillRect(r, QColor(OUTER))
        p.fillRect(r.adjusted(1,1,-1,-1), QColor(INNER))
        p.fillRect(r.adjusted(3,3,-3,-3), QColor(PANEL))
        p.fillRect(4,5,3,max(0,self.height()-10),QColor(ACCENT))
        p.translate(self.PAD_X,self.PAD_Y)
        p.setClipRect(QRectF(0,0,max(0,self.width()-2*self.PAD_X),max(0,self.height()-2*self.PAD_Y)))
        context = QAbstractTextDocumentLayout.PaintContext()
        context.palette.setColor(QPalette.ColorRole.Text, QColor(TEXT))
        self.doc.documentLayout().draw(p, context)
        p.end()
