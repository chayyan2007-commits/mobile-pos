"""All animation in one place. Short, never blocks clicks or typing."""
from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QLabel, QWidget

from .. import services
from . import theme


def animate(owner, key, start, end, ms, step, done=None, curve=QEasingCurve.OutCubic):
    """Run step(value) from start to end. Starting the same key again replaces the old run."""
    running = getattr(owner, "_animations", None)
    if running is None:
        running = owner._animations = {}
    if key in running:
        running[key].stop()
        running[key].deleteLater()
    anim = running[key] = QVariantAnimation(owner)
    anim.setStartValue(float(start))
    anim.setEndValue(float(end))
    anim.setDuration(ms)
    anim.setEasingCurve(curve)
    anim.valueChanged.connect(step)
    if done:
        anim.finished.connect(done)
    anim.start()
    return anim


def smooth_wheel(area, event):
    """Glide for a mouse wheel. Touchpads already send small steps: leave those alone."""
    turn, bar = event.angleDelta().y(), area.verticalScrollBar()
    if not turn or not event.pixelDelta().isNull() or bar.minimum() == bar.maximum():
        return False
    moving = getattr(area, "_wheel_target", None)
    base = bar.value() if moving is None else moving
    target = area._wheel_target = max(bar.minimum(), min(bar.maximum(), base - turn))

    def end():
        area._wheel_target = None

    animate(area, "wheel", bar.value(), target, 220, lambda v: bar.setValue(round(v)), end)
    event.accept()
    return True


class CountLabel(QLabel):
    """A money figure that rolls to its new value."""

    def __init__(self, text="", **kwargs):
        super().__init__(text, **kwargs)
        self.setTextFormat(Qt.PlainText)
        self.amount = 0

    def set_amount(self, paisa):
        if paisa == self.amount:
            self.setText(services.fmt(paisa))
            return
        start, self.amount = self.amount, paisa

        def step(t):
            value = paisa if t >= 1 else round((start + (paisa - start) * t) / 100) * 100
            self.setText(services.fmt(value))

        animate(self, "count", 0, 1, 260, step)


class Toast(QLabel):
    """A short confirmation that slides up from the bottom and leaves by itself."""

    def __init__(self, window):
        super().__init__(window, objectName="toast")
        self.setTextFormat(Qt.PlainText)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.timer = QTimer(self, singleShot=True, interval=3500)
        self.timer.timeout.connect(self.leave)
        self.hide()

    def place(self, shown):
        window = self.parentWidget()
        self.move((window.width() - self.width()) // 2,
                  round(window.height() - shown * (self.height() + 24)))

    def say(self, text):
        self.setText(text)
        self.adjustSize()
        self.show()
        self.raise_()
        animate(self, "slide", 0, 1, 300, self.place, curve=QEasingCurve.OutQuart)
        self.timer.start()

    def leave(self):
        animate(self, "slide", 1, 0, 200, self.place, self.hide, QEasingCurve.InCubic)


class SaleDone(QWidget):
    """A tick draws itself after a sale. Clicks pass through, so the next sale can start at once."""

    WIDTH, HEIGHT = 340, 270

    def __init__(self, window, title, detail):
        super().__init__(window)
        self.title, self.detail = title, detail
        self.enter, self.tick, self.opacity = 0.0, 0.0, 1.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry((window.width() - self.WIDTH) // 2, (window.height() - self.HEIGHT) // 2,
                         self.WIDTH, self.HEIGHT)
        self.show()
        self.raise_()
        animate(self, "enter", 0, 1, 240, lambda v: self.set("enter", v), curve=QEasingCurve.OutQuart)
        animate(self, "tick", 0, 1, 560, lambda v: self.set("tick", v), curve=QEasingCurve.InOutCubic)
        QTimer.singleShot(1300, self, lambda: animate(
            self, "leave", 1, 0, 220, lambda v: self.set("opacity", v), self.deleteLater))

    def set(self, name, value):
        setattr(self, name, value)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(self.opacity * self.enter)
        p.translate(self.WIDTH / 2, self.HEIGHT / 2 + (1 - self.enter) * 12)
        p.setPen(Qt.NoPen)
        for spread in range(12, 0, -2):  # soft shadow
            p.setBrush(QColor(10, 40, 38, 9))
            p.drawRoundedRect(QRectF(-150 - spread, -112 - spread + 4, 300 + 2 * spread,
                                     224 + 2 * spread), 18 + spread, 18 + spread)
        p.setBrush(QColor(theme.PAPER))
        p.drawRoundedRect(QRectF(-150, -112, 300, 224), 18, 18)
        p.setBrush(QColor(theme.ACCENT))
        p.drawEllipse(QRectF(-38, -90, 76, 76))

        path = QPainterPath(QPointF(-17, -51))
        path.lineTo(-5, -38)
        path.lineTo(18, -64)
        if self.tick > 0.05:
            drawn = QPainterPath(path.pointAtPercent(0))
            steps = 40
            for i in range(1, steps + 1):
                at = min(i / steps, self.tick)
                drawn.lineTo(path.pointAtPercent(at))
                if at == self.tick:
                    break
            p.strokePath(drawn, QPen(QColor(theme.PAPER), 6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))

        p.setPen(QColor(theme.INK))
        font = QFont(self.font())
        font.setPixelSize(28)
        font.setBold(True)
        p.setFont(font)
        p.drawText(QRectF(-150, 10, 300, 44), Qt.AlignCenter, self.title)
        font.setPixelSize(14)
        font.setBold(False)
        p.setFont(font)
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(-150, 58, 300, 28), Qt.AlignCenter, self.detail)


def shake(widget):
    """For a wrong PIN."""
    home = widget.pos()

    def step(t):
        offset = 0 if t >= 1 else round(9 * (1 - t) * (1 if int(t * 8) % 2 == 0 else -1))
        widget.move(home.x() + offset, home.y())

    animate(widget, "shake", 0, 1, 360, step, curve=QEasingCurve.Linear)


class NavBar(QWidget):
    """Tab buttons with a white pill that glides to the chosen one."""

    def __init__(self):
        super().__init__()
        self.pill, self.current = QRectF(), None

    def select(self, button):
        self.current = button
        start, end = QRectF(self.pill), QRectF(button.geometry())

        def step(t):
            self.pill = QRectF(start.x() + (end.x() - start.x()) * t,
                               start.y() + (end.y() - start.y()) * t, end.width(), end.height())
            self.update()

        if start.isEmpty():
            step(1)
        else:
            animate(self, "pill", 0, 1, 180, step)

    def event(self, event):
        if event.type() in (QEvent.Resize, QEvent.Show) and self.current:
            result = super().event(event)
            self.pill = QRectF(self.current.geometry())
            self.update()
            return result
        return super().event(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.PAPER))
        p.drawRoundedRect(self.pill, 12, 12)
