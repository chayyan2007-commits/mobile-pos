"""Small widgets shared by all screens."""
import math

from PySide6.QtCore import (QAbstractTableModel, QDate, QModelIndex, QRectF, Qt, QTimer, Signal)
from PySide6.QtGui import QColor, QPainter, QTextCharFormat
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QComboBox, QDateEdit, QDialog,
                               QDialogButtonBox, QDoubleSpinBox, QFrame, QHBoxLayout, QHeaderView,
                               QLabel, QPushButton, QStyle, QStyledItemDelegate, QTableView,
                               QToolTip, QVBoxLayout, QWidget)

from .. import services
from . import motion, theme


def button(text, slot, kind=""):
    """kind: "" (white) or a colour from theme.BUTTONS."""
    b = QPushButton(text.replace("&", "&&"), objectName=kind)  # a single & would vanish
    b.clicked.connect(lambda _=False: slot())
    b.setAutoDefault(False)
    return b


def icon_button(name, tip, slot, kind="icon"):
    b = button("", slot, kind)
    b.setIcon(theme.icon(name))
    b.setToolTip(tip)
    b.setAccessibleName(tip)
    return b


def label(text="", kind="", wrap=False):
    result = QLabel(text, objectName=kind)
    result.setTextFormat(Qt.PlainText)  # names may contain < or >
    result.setWordWrap(wrap)
    return result


def rule():
    return QFrame(objectName="rule")


def row(*items):
    """Horizontal layout; an int adds stretch, a string becomes a label."""
    layout = QHBoxLayout()
    layout.setSpacing(8)
    for item in items:
        if isinstance(item, int):
            layout.addStretch(item)
        else:
            layout.addWidget(QLabel(item) if isinstance(item, str) else item)
    return layout


def page(widget, margins=(24, 20, 24, 16)):
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(*margins)
    layout.setSpacing(12)
    return layout


class MoneyBox(QDoubleSpinBox):
    def __init__(self, value=0):
        super().__init__()
        self.setRange(0, 1_000_000_000)
        self.setDecimals(0)
        self.setGroupSeparatorShown(True)
        self.setPrefix("Rs ")
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.setAlignment(Qt.AlignRight)
        self.setValue(value / 100)

    def paisa(self):
        return round(self.value()) * 100

    def focusInEvent(self, event):
        super().focusInEvent(event)
        QTimer.singleShot(0, self.selectAll)  # typing replaces the old amount

    def wheelEvent(self, event):
        event.ignore()  # scrolling a list must never change a price


def date_box(day=None):
    edit = QDateEdit(day or QDate.currentDate(), calendarPopup=True)
    edit.setDisplayFormat("dd MMM yyyy")
    edit.setMinimumDate(QDate(2000, 1, 1))
    plain = QTextCharFormat()
    plain.setForeground(QColor(theme.INK))
    for weekday in (Qt.Saturday, Qt.Sunday):  # red by default
        edit.calendarWidget().setWeekdayTextFormat(weekday, plain)
    return edit


class Badge(str):
    """A table value shown as a coloured status. colors is one of theme.GOOD, WARN, BAD."""

    def __new__(cls, text, colors):
        self = super().__new__(cls, text)
        self.colors = colors
        return self


class BadgeDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        colors = index.data(BADGE)
        if not colors:
            return super().paint(painter, option, index)
        text = index.data()
        self.initStyleOption(option, index)
        option.text = ""
        option.widget.style().drawControl(QStyle.CE_ItemViewItem, option, painter, option.widget)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        width = option.fontMetrics.horizontalAdvance(text) + 20
        box = QRectF(option.rect.x() + 8, option.rect.center().y() - 11, width, 24)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(colors[1]))
        painter.drawRoundedRect(box, 12, 12)
        painter.setPen(QColor(colors[0]))
        painter.drawText(box, Qt.AlignCenter, text)
        painter.restore()


# Looked up once: Qt asks for these thousands of times, and Python enums are slow to combine.
DISPLAY, ALIGN, FOREGROUND, BADGE = (int(Qt.DisplayRole), int(Qt.TextAlignmentRole),
                                     int(Qt.ForegroundRole), int(Qt.UserRole) + 1)
LEFT, RIGHT = Qt.AlignVCenter | Qt.AlignLeft, Qt.AlignVCenter | Qt.AlignRight


class Rows(QAbstractTableModel):
    """Table data. The view asks only for the rows on screen, so long lists stay fast."""

    def __init__(self, table, headers):
        super().__init__(table)
        self.table, self.headers = table, list(headers)
        self.rows, self.ids, self.muted = [], None, set()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.headers)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == DISPLAY:
            return self.headers[section]
        if orientation == Qt.Horizontal and role == ALIGN:
            return RIGHT if section in self.table.right else LEFT
        return None

    def data(self, index, role=Qt.DisplayRole):
        if role == DISPLAY:
            return str(self.rows[index.row()][index.column()])
        if role == ALIGN:
            return RIGHT if index.column() in self.table.right else LEFT
        if role == FOREGROUND and index.row() in self.muted:
            return QColor(theme.MUTED)
        if role == BADGE:
            return getattr(self.rows[index.row()][index.column()], "colors", None)
        return None


class Table(QTableView):
    def __init__(self, headers, stretch=0, right=(), empty="Nothing to show."):
        super().__init__()
        self.right, self.empty = set(right), empty
        self.rows = Rows(self, headers)
        self.setModel(self.rows)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setShowGrid(False)
        self.setItemDelegate(BadgeDelegate(self))
        self.setTabKeyNavigation(False)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(42)
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setResizeContentsPrecision(30)  # measure some rows, not thousands
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(stretch, QHeaderView.Stretch)

    def fill(self, rows, ids=None, muted=()):
        """ids belong to the rows, for selected_id(); muted holds row numbers."""
        self.rows.beginResetModel()
        self.rows.rows, self.rows.ids, self.rows.muted = rows, ids, set(muted)
        self.rows.endResetModel()

    def set_header(self, column, text):
        self.rows.headers[column] = text
        self.rows.headerDataChanged.emit(Qt.Horizontal, column, column)

    def fit(self):
        """Exactly as tall as its rows."""
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFixedHeight(self.horizontalHeader().sizeHint().height()
                            + self.verticalHeader().length() + 2)

    def has_selection(self):
        return self.selectionModel().hasSelection()

    def selected_id(self, message="Select a row first."):
        if not self.has_selection():
            raise services.POSError(message)
        return self.rows.ids[self.selectionModel().selectedRows()[0].row()]

    def wheelEvent(self, event):
        if not motion.smooth_wheel(self, event):
            super().wheelEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.rows.rows:
            p = QPainter(self.viewport())
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.viewport().rect().adjusted(24, 0, -24, 0),
                       Qt.AlignCenter | Qt.TextWordWrap, self.empty)


def message(parent, title, text, ok="OK", back=None):
    """Plain message without the coloured system icons. True if ok was pressed."""
    layout = QVBoxLayout()
    layout.addWidget(label(text, wrap=True))
    return dialog(parent, title, layout, lambda: None, ok, back)


def confirm(parent, title, text, ok):
    return message(parent, title, text, ok, "Go back")


def dialog(parent, title, layout, on_ok, ok="Save", back="Go back"):
    """Stays open and shows the problem if on_ok raises, so typed data is not lost."""
    d = QDialog(parent)
    d.setWindowTitle(title)
    d.setMinimumWidth(440)
    error = label(kind="error", wrap=True)
    error.hide()
    box = QDialogButtonBox()
    accept_button = box.addButton(ok, QDialogButtonBox.AcceptRole)
    danger = {"Delete product", "Delete expense", "Cancel bill", "Remove stock", "Replace all data"}
    accept_button.setObjectName("destroy" if ok in danger else "primary")
    accept_button.setDefault(True)
    if back:
        box.addButton(back, QDialogButtonBox.RejectRole).setAutoDefault(False)

    def accept():
        try:
            on_ok()
        except services.POSError as exc:
            error.setText(str(exc))
            error.show()
            return
        d.accept()

    box.accepted.connect(accept)
    box.rejected.connect(d.reject)
    outer = page(d, (24, 24, 24, 20))
    outer.setSpacing(16)
    outer.addLayout(layout)
    outer.addWidget(error)
    outer.addWidget(box)
    return d.exec() == QDialog.Accepted


class PeriodPicker(QWidget):
    changed = Signal()

    def __init__(self, default="Today"):
        super().__init__()
        self.combo = QComboBox()
        self.combo.addItems(services.PERIODS)
        self.combo.setMinimumWidth(130)
        self.start, self.end = date_box(), date_box()
        layout = row(self.combo, self.start, "to", self.end)
        layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(layout)
        self.combo.setCurrentText(default)
        self._apply()
        self.combo.currentTextChanged.connect(self._on_combo)
        self.start.dateChanged.connect(self._on_date)
        self.end.dateChanged.connect(self._on_date)

    def _apply(self):
        name = self.combo.currentText()
        if name != "Custom":
            for edit, day in zip((self.start, self.end), services.period(name)):
                edit.blockSignals(True)
                edit.setDate(QDate(day.year, day.month, day.day))
                edit.blockSignals(False)

    def _on_combo(self, _):
        self._apply()
        self.changed.emit()

    def _on_date(self, _):
        self.combo.blockSignals(True)
        self.combo.setCurrentText("Custom")
        self.combo.blockSignals(False)
        self.changed.emit()

    def range(self):
        self._apply()  # "Today" must still be right if the app stayed open overnight
        a, b = self.start.date().toPython(), self.end.date().toPython()
        return min(a, b), max(a, b)

    def previous(self):
        return services.previous_period(self.combo.currentText(), *self.range())

    def title(self):
        name = self.combo.currentText()
        if name != "Custom":
            return name
        a, b = self.range()
        return services.day_label(a) if a == b else f"{services.day_label(a)} to {services.day_label(b)}"


def nice_step(span, count=3):
    """A round distance between grid lines: 1, 2 or 5 times a power of ten."""
    raw = max(span / count, 1)
    power = 10 ** math.floor(math.log10(raw))
    return next(m * power for m in (1, 2, 5, 10) if m * power >= raw)


class BarChart(QWidget):
    """One series is solid. With two, the first (earlier) one is pale."""

    def __init__(self):
        super().__init__()
        self.labels, self.series, self.names, self.slots = [], [], [], []
        self.grown = 1.0
        self.setMinimumHeight(170)
        self.setMouseTracking(True)

    def set_data(self, labels, series, names=()):
        if (labels, series, names) != (self.labels, self.series, self.names):
            self.labels, self.series, self.names = labels, series, names
            motion.animate(self, "grow", 0, 1, 260, self.grow)

    def grow(self, value):
        self.grown = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self.slots = []
        values = [v / 100 for s in self.series for v in s]
        if not any(values):
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.rect(), Qt.AlignCenter, "No sales in this period.")
            return
        high, low = max(0, *values), min(0, *values)
        step = nice_step(high - low)
        high, low = math.ceil(high / step) * step, math.floor(low / step) * step
        metrics = p.fontMetrics()
        ticks = [low + i * step for i in range(round((high - low) / step) + 1)]
        left = max(metrics.horizontalAdvance(f"{t:,.0f}") for t in ticks) + 12
        top, bottom, right = (34 if self.names else 12), self.height() - 28, self.width() - 4
        scale = (bottom - top) / (high - low)
        zero = top + high * scale

        for tick in ticks:
            y = round(zero - tick * scale)
            p.setPen(QColor(theme.INK if tick == 0 else theme.LINE))
            p.drawLine(int(left), y, right, y)
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(0, y - 10, left - 10, 20), Qt.AlignRight | Qt.AlignVCenter, f"{tick:,.0f}")

        slot = (right - left) / len(self.labels)
        width = min(slot * 0.68 / len(self.series), 56)
        widest = max(metrics.horizontalAdvance(text) for text in self.labels) + 14
        every = max(1, math.ceil(widest / slot))
        for i, text in enumerate(self.labels):
            x = left + i * slot
            start = x + (slot - width * len(self.series)) / 2
            for n, data in enumerate(self.series):
                height = data[i] / 100 * scale * self.grown
                if height:
                    rect = QRectF(start + n * width + 1, zero - height, max(width - 2, 1), height)
                    self.bar(p, rect.normalized(), n, 4)
            if i % every == 0:
                box = QRectF(x + slot / 2 - widest / 2, bottom + 6, widest, 20)
                box.moveLeft(min(max(box.left(), 0), self.width() - widest))
                p.setPen(QColor(theme.MUTED))
                p.drawText(box, Qt.AlignCenter, text)
            self.slots.append((x, x + slot, i))

        x = left
        for n, name in enumerate(self.names):
            self.bar(p, QRectF(x + 1, 7, 11, 11), n)
            p.setPen(QColor(theme.INK))
            p.drawText(int(x) + 20, 17, name)
            x += metrics.horizontalAdvance(name) + 44

    def bar(self, p, rect, n, radius=2):
        earlier = len(self.series) > 1 and n == 0
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.ACCENT_PALE if earlier else theme.ACCENT))
        radius = min(radius, rect.width() / 2, rect.height() / 2)
        p.drawRoundedRect(rect, radius, radius)

    def mouseMoveEvent(self, event):
        x = event.position().x()
        for a, b, i in self.slots:
            if a <= x < b:
                lines = [self.labels[i]]
                for n, data in enumerate(self.series):
                    name = f"{self.names[n]}: " if self.names else ""
                    lines.append(name + services.fmt(data[i]))
                QToolTip.showText(event.globalPosition().toPoint(), "\n".join(lines), self)
                return
        QToolTip.hideText()
