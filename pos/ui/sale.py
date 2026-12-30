"""Register screen: product tiles on the left, the current sale on the right."""
import html
import math

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (QAbstractScrollArea, QAbstractSpinBox, QApplication, QButtonGroup,
                               QFrame, QGridLayout, QHBoxLayout, QLineEdit, QListWidget, QScrollArea,
                               QSpinBox, QToolTip, QVBoxLayout, QWidget)

from .. import services
from ..services import POSError, fmt
from . import motion, theme
from .common import MoneyBox, button, confirm, dialog, icon_button, label, page, row, rule

TILE_WIDTH, TILE_HEIGHT, GAP = 164, 150, 12


def pick_imei(parent, product, units):
    """units: {imei: id}. Typing the last digits is enough to find a phone."""
    search = QLineEdit(placeholderText="Type any part of the IMEI")
    choices = QListWidget()

    def show(text):
        choices.clear()
        choices.addItems([imei for imei in units if text.strip() in imei])
        choices.setCurrentRow(0)

    def check():
        if not choices.currentItem():
            raise POSError("No phone in stock matches this IMEI.")

    search.textChanged.connect(show)
    show("")
    layout = QVBoxLayout()
    layout.setSpacing(12)
    layout.addWidget(label(product, "heading"))
    layout.addWidget(search)
    layout.addWidget(choices)
    if dialog(parent, "Select IMEI", layout, check, ok="Add to cart"):
        return choices.currentItem().text()
    return None


def cash_choices(total):
    """The exact amount and the notes a customer is likely to hand over (paisa)."""
    rupees = math.ceil(total / 100)
    choices = [rupees] + [math.ceil(rupees / note) * note for note in (500, 1000, 5000)]
    return [value * 100 for value in dict.fromkeys(choices)]


def take_payment(parent, total):
    """Payment window. True when the cashier confirms the money."""
    cash = MoneyBox(total)
    change = label(kind="total")

    def update():
        short = total - cash.paisa()
        change.setText(f"Short {fmt(short)}" if short > 0 else f"Change {fmt(-short)}")

    cash.valueChanged.connect(lambda _: update())
    quick = QHBoxLayout()
    for amount in cash_choices(total):
        title = "Exact" if amount == cash_choices(total)[0] else fmt(amount)
        quick.addWidget(button(title, lambda a=amount: cash.setValue(a / 100)))
    layout = QVBoxLayout()
    layout.setSpacing(12)
    layout.addWidget(label("Amount due", "muted"), alignment=Qt.AlignHCenter)
    layout.addWidget(label(fmt(total), "due"), alignment=Qt.AlignHCenter)
    layout.addWidget(label("Cash received"))
    layout.addWidget(cash)
    layout.addLayout(quick)
    layout.addWidget(change, alignment=Qt.AlignHCenter)
    update()

    def check():
        if cash.paisa() < total:
            raise POSError("The cash received is less than the amount due.")

    return dialog(parent, "Payment", layout, check, ok="Complete sale")


class TileGrid(QAbstractScrollArea):
    """Product cards, as many columns as fit. Draws only the cards on screen, so thousands of
    products open as fast as ten. Arrow keys move, Enter adds."""

    chosen = Signal(int)

    def __init__(self):
        super().__init__()
        self.products, self.colors, self.empty = [], {}, ""
        self.columns, self.card = 1, TILE_WIDTH
        self.hovered = self.pressed = self.current = -1
        self.heat = {}  # how strongly each card is highlighted, 0 to 1
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.TabFocus)
        self.viewport().setMouseTracking(True)
        self.viewport().setAutoFillBackground(False)
        self.setAccessibleName("Products")
        self.fonts = {}
        for size, bold in ((12, False), (14, True), (15, True), (17, True)):
            font = QFont(QApplication.font())
            font.setPixelSize(size)
            font.setBold(bold)
            self.fonts[size] = font, QFontMetrics(font)

    def show_products(self, products, colors, empty, top=False):
        self.products, self.colors, self.empty = products, colors, empty
        self.hovered = self.pressed = self.current = -1
        self.heat = {}
        self.arrange()
        if top:
            self.verticalScrollBar().setValue(0)
        self.viewport().update()

    def arrange(self):
        width = self.viewport().width()
        self.columns = max(1, (width + GAP) // (TILE_WIDTH + GAP))
        self.card = (width - GAP * (self.columns - 1)) / self.columns
        rows = math.ceil(len(self.products) / self.columns)
        bar = self.verticalScrollBar()
        bar.setRange(0, max(0, rows * (TILE_HEIGHT + GAP) - GAP - self.viewport().height()))
        bar.setPageStep(self.viewport().height())
        bar.setSingleStep(40)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def rect_of(self, i):
        return QRectF(i % self.columns * (self.card + GAP),
                      i // self.columns * (TILE_HEIGHT + GAP) - self.verticalScrollBar().value(),
                      self.card, TILE_HEIGHT)

    def index_at(self, point):
        y = point.y() + self.verticalScrollBar().value()
        i = int(y // (TILE_HEIGHT + GAP)) * self.columns + int(point.x() // (self.card + GAP))
        return i if 0 <= i < len(self.products) and self.rect_of(i).contains(point) else -1

    def hover(self, i):
        if i == self.hovered:
            return
        for card, goal in ((self.hovered, 0), (i, 1)):
            if card >= 0:
                motion.animate(self, f"heat{card}", self.heat.get(card, 0), goal, 160,
                               lambda v, card=card: self.warm(card, v))
        self.hovered = i
        self.viewport().setCursor(Qt.PointingHandCursor if i >= 0 else Qt.ArrowCursor)

    def warm(self, i, value):
        self.heat[i] = value
        if i < len(self.products):
            self.viewport().update(self.rect_of(i).toAlignedRect().adjusted(-2, -2, 2, 2))

    def scrollContentsBy(self, dx, dy):
        self.viewport().update()

    def mouseMoveEvent(self, event):
        self.hover(self.index_at(event.position()))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.pressed = self.index_at(event.position())
            self.viewport().update()

    mouseDoubleClickEvent = mousePressEvent  # a fast second click adds one more

    def mouseReleaseEvent(self, event):
        i, self.pressed = self.pressed, -1
        self.viewport().update()
        if event.button() == Qt.LeftButton and i >= 0 and i == self.index_at(event.position()):
            self.chosen.emit(self.products[i]["id"])

    def wheelEvent(self, event):
        if not motion.smooth_wheel(self, event):
            super().wheelEvent(event)

    def viewportEvent(self, event):
        if event.type() == QEvent.Leave:
            self.hover(-1)
        elif event.type() == QEvent.ToolTip:
            i = self.index_at(QPointF(event.pos()))
            if i >= 0:
                product = self.products[i]
                QToolTip.showText(event.globalPos(), f"<qt>{html.escape(product['name'])}<br>"
                                  f"{html.escape(product['brand'])}</qt>", self.viewport())
            return True
        return super().viewportEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.move_to(max(self.current, 0))

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.viewport().update()

    def move_to(self, i):
        if 0 <= i < len(self.products):
            self.current = i
            rect, bar = self.rect_of(i), self.verticalScrollBar()
            if rect.top() < 0:
                bar.setValue(bar.value() + math.floor(rect.top()))
            elif rect.bottom() > self.viewport().height():
                bar.setValue(bar.value() + math.ceil(rect.bottom() - self.viewport().height()))
            self.viewport().update()

    def keyPressEvent(self, event):
        steps = {Qt.Key_Left: -1, Qt.Key_Right: 1, Qt.Key_Up: -self.columns, Qt.Key_Down: self.columns}
        if event.key() in steps:
            self.move_to(self.current + steps[event.key()])
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and self.current >= 0:
            self.chosen.emit(self.products[self.current]["id"])
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self.viewport())
        if not self.products:
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.viewport().rect(), Qt.AlignCenter | Qt.TextWordWrap, self.empty)
            return
        p.setRenderHint(QPainter.Antialiasing)
        area, scroll = event.rect(), self.verticalScrollBar().value()
        first = (area.top() + scroll) // (TILE_HEIGHT + GAP) * self.columns
        last = ((area.bottom() + scroll) // (TILE_HEIGHT + GAP) + 1) * self.columns
        for i in range(max(first, 0), min(last, len(self.products))):
            self.paint_card(p, i)

    def paint_card(self, p, i):
        product, rect, heat = self.products[i], self.rect_of(i), self.heat.get(i, 0)
        stock = product["stock"]
        tint, ink = self.colors.get(product["category"], theme.PLAIN) if stock else theme.PLAIN
        p.setPen(QPen(theme.blend(theme.LINE, theme.ACCENT, heat if stock else heat * 0.3), 1 + 0.5 * heat))
        if self.hasFocus() and i == self.current:
            p.setPen(QPen(QColor(theme.ACCENT), 2))
        p.setBrush(QColor(theme.SELECT if i == self.pressed and stock else theme.PAPER))
        p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 12, 12)
        p.translate(rect.topLeft())

        def text(x, y, w, h, size, color, value, align=Qt.AlignLeft):
            font, metrics = self.fonts[size]
            p.setFont(font)
            p.setPen(QColor(color))
            p.drawText(QRectF(x, y, w, h), align | Qt.AlignVCenter,
                       metrics.elidedText(value, Qt.ElideRight, int(w)))

        badge = QRectF(14, 14, 40, 40)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(tint))
        p.drawRoundedRect(badge, 10, 10)
        initials = "".join(word[0] for word in product["name"].split()[:2]).upper()
        text(14, 14, 40, 40, 15, ink, initials, Qt.AlignHCenter)

        left = "Out of stock" if not stock else f"{stock} left"
        color, back = (theme.BAD if not stock else theme.WARN if stock <= product["low_stock"]
                       else (theme.MUTED, theme.PANEL))
        width = self.fonts[12][1].horizontalAdvance(left) + 16
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(back))
        p.drawRoundedRect(QRectF(rect.width() - 12 - width, 14, width, 22), 11, 11)
        text(rect.width() - 12 - width, 14, width, 22, 12, color, left, Qt.AlignHCenter)

        main, width = theme.INK if stock else theme.MUTED, rect.width() - 28
        text(14, 64, width, 20, 14, main, product["name"])
        text(14, 85, width, 18, 12, theme.MUTED, product["brand"] or product["category"])
        text(14, 113, width, 24, 17, main, fmt(product["sale_price"]))
        p.translate(-rect.topLeft())


class ChipArea(QScrollArea):
    """Category buttons in one line; the wheel scrolls sideways."""

    def wheelEvent(self, event):
        bar = self.horizontalScrollBar()
        turn = event.angleDelta().y() or event.angleDelta().x()
        motion.animate(self, "wheel", bar.value(), bar.value() - turn, 200,
                       lambda v: bar.setValue(round(v)))
        event.accept()


class QuantityBox(QSpinBox):
    def wheelEvent(self, event):
        event.ignore()  # scrolling the cart must never change a quantity


class Stepper(QWidget):
    def __init__(self, value, maximum, on_change):
        super().__init__()
        self.box = QuantityBox(minimum=1, maximum=maximum, value=value)
        self.box.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.box.setAlignment(Qt.AlignCenter)
        self.box.setFixedWidth(46)
        self.box.setAccessibleName("Quantity")
        self.box.valueChanged.connect(on_change)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(icon_button("minus", "One less", self.box.stepDown))
        layout.addWidget(self.box)
        layout.addWidget(icon_button("plus", "One more", self.box.stepUp))


class CartLine(QWidget):
    def __init__(self, line, on_change, on_remove):
        super().__init__(objectName="cartLine")
        self.line, self.glow = line, 0
        self.total = label(kind="strong")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 10, 4, 10)
        layout.setSpacing(6)
        name = label(line["name"], "strong", wrap=True)
        top = row(name, self.total,
                  icon_button("remove", f"Remove {line['name']}", lambda: on_remove(line), "bare"))
        top.setStretch(0, 1)
        layout.addLayout(top)

        price = MoneyBox(line["unit_price"])
        price.setFixedWidth(118)
        price.setAccessibleName(f"Price of {line['name']}")
        price.valueChanged.connect(lambda v: on_change(line, "unit_price", round(v) * 100))
        if line["imei_id"]:
            quantity = label(f"IMEI {line['imei']}", "muted")
        else:
            quantity = Stepper(line["qty"], max(line["stock"], 1),
                               lambda v: on_change(line, "qty", v))
        layout.addLayout(row(quantity, 1, price))
        self.update_total()

    def update_total(self):
        self.total.setText(fmt(self.line["qty"] * self.line["unit_price"]))

    def set_glow(self, value):
        self.glow = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        tint = QColor(theme.ACCENT)
        tint.setAlpha(round(self.glow))
        p.fillRect(self.rect(), tint)
        p.fillRect(0, self.height() - 1, self.width(), 1, QColor(theme.LINE))


class SaleTab(QWidget):
    def __init__(self, con, user):
        super().__init__()
        self.con, self.user = con, user
        self.cart = []  # dicts: product_id, name, qty, unit_price, imei_id, imei, stock
        self.rows = []
        self.category, self.chip_names = "", None

        self.search = QLineEdit(placeholderText="Search products by name or brand")
        self.search.setClearButtonEnabled(True)
        self.search.setObjectName("search")
        self.search.textChanged.connect(lambda _: self.load_products(top=True))
        self.search.returnPressed.connect(self.add_first)
        self.chips = QButtonGroup(self)
        chip_holder = QWidget()
        self.chip_row = QHBoxLayout(chip_holder)
        self.chip_row.setContentsMargins(0, 0, 0, 0)
        self.chip_row.setSpacing(8)
        chip_area = ChipArea(objectName="chips")
        chip_area.setWidgetResizable(True)
        chip_area.setWidget(chip_holder)
        chip_area.setFixedHeight(46)
        chip_area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.grid = TileGrid()
        self.grid.chosen.connect(self.add)
        left = QWidget()
        box = page(left, (0, 0, 0, 0))
        box.addWidget(self.search)
        box.addWidget(chip_area)
        box.addWidget(self.grid, 1)

        self.lines = QScrollArea()
        self.lines.setWidgetResizable(True)
        self.lines.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.discount = MoneyBox()
        self.discount.setFixedWidth(130)
        self.discount.valueChanged.connect(lambda _: self.update_totals())
        self.subtotal_label = label()
        self.total_label = motion.CountLabel(objectName="total")
        self.count_label = label(kind="muted")
        self.done_button = button("", self.complete, "large")
        self.clear_button = button("Clear", self.clear, "danger")

        sums = QGridLayout()
        sums.setVerticalSpacing(8)
        sums.setColumnStretch(0, 1)
        for r, (title, value) in enumerate([(label("Subtotal"), self.subtotal_label),
                                            (label("Discount"), self.discount),
                                            (label("Total", "heading"), self.total_label)]):
            sums.addWidget(title, r, 0)
            sums.addWidget(value, r, 1, Qt.AlignRight)

        right = QFrame(objectName="card")
        right.setFixedWidth(392)
        box = page(right, (16, 16, 16, 16))
        box.addLayout(row(label("Current sale", "heading"), self.count_label, 1, self.clear_button))
        box.addWidget(self.lines, 1)
        box.addWidget(rule())
        box.addLayout(sums)
        box.addWidget(self.done_button)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(left, 1)
        layout.addWidget(right)
        QShortcut(QKeySequence("F9"), self, self.complete, context=Qt.WidgetWithChildrenShortcut)
        self.refresh()

    def refresh(self):
        names = services.categories(self.con)
        if self.category not in names:
            self.category = ""
        if names != self.chip_names:
            self.chip_names = names
            self.draw_chips(names)
        self.load_products()
        self.check_cart()
        self.draw_cart()
        self.search.setFocus()

    def draw_chips(self, names):
        while self.chip_row.count():
            item = self.chip_row.takeAt(0)
            if item.widget():
                self.chips.removeButton(item.widget())
                item.widget().deleteLater()
        for name in ["", *names]:
            chip = button(name or "All", lambda n=name: self.choose(n), "chip")
            chip.setCheckable(True)
            chip.setChecked(name == self.category)
            self.chips.addButton(chip)
            self.chip_row.addWidget(chip)
        self.chip_row.addStretch(1)

    def check_cart(self):
        """Stock may have changed in Inventory while this sale was open."""
        kept = []
        for line in self.cart:
            product = services.get_product(self.con, line["product_id"])
            line["stock"] = product["stock"]
            line["qty"] = min(line["qty"], product["stock"])
            units = {i["id"] for i in services.available_imeis(self.con, product["id"])}
            if product["stock"] and (not line["imei_id"] or line["imei_id"] in units):
                kept.append(line)
        self.cart = kept

    def choose(self, category):
        self.category = category
        self.load_products(top=True)

    def load_products(self, top=False):
        self.found = services.list_products(self.con, self.search.text(), self.category)
        self.grid.show_products(
            self.found, theme.category_colors(self.chip_names),
            "No product matches this search." if self.search.text() or self.category
            else "No products yet. The owner adds them in Inventory.", top)

    def add_first(self):
        if len(self.found) == 1:
            self.add(self.found[0]["id"])

    def add(self, product_id):
        product = services.get_product(self.con, product_id)
        if product["stock"] <= 0:
            raise POSError(f"{product['name']} is out of stock.")
        line = {"product_id": product["id"], "name": product["name"], "qty": 1,
                "unit_price": product["sale_price"], "imei_id": None, "imei": "",
                "stock": product["stock"]}
        if product["track_imei"]:
            taken = {x["imei_id"] for x in self.cart}
            free = {i["imei"]: i["id"] for i in services.available_imeis(self.con, product["id"])
                    if i["id"] not in taken}
            if not free:
                raise POSError("All phones of this model are already in the cart.")
            imei = pick_imei(self, product["name"], free)
            if imei is None:
                return
            line.update(imei_id=free[imei], imei=imei)
        else:
            for index, existing in enumerate(self.cart):
                if existing["product_id"] == product["id"]:
                    if existing["qty"] >= product["stock"]:
                        raise POSError(f"Only {product['stock']} in stock.")
                    existing["qty"] += 1
                    self.draw_cart()
                    self.highlight(index)
                    return
        self.cart.append(line)
        if self.search.text():
            self.search.clear()
        self.draw_cart()
        self.highlight(len(self.cart) - 1)

    def highlight(self, index):
        widget = self.rows[index]
        motion.animate(widget, "glow", 56, 0, 800, widget.set_glow)
        self.lines.widget().adjustSize()
        self.lines.ensureWidgetVisible(widget)

    def draw_cart(self):
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.rows = [CartLine(line, self.edit, self.remove) for line in self.cart]
        for widget in self.rows:
            layout.addWidget(widget)
        if not self.rows:
            empty = label("Tap a product to start a sale.", "muted", wrap=True)
            empty.setAlignment(Qt.AlignCenter)
            layout.addWidget(empty, 1)
        else:
            layout.addStretch(1)
        self.lines.setWidget(content)
        self.update_totals()

    def edit(self, line, key, value):
        line[key] = value
        self.update_totals()

    def subtotal(self):
        return sum(x["qty"] * x["unit_price"] for x in self.cart)

    def update_totals(self):
        for widget in self.rows:
            widget.update_total()
        total = max(self.subtotal() - self.discount.paisa(), 0)
        items = sum(x["qty"] for x in self.cart)
        self.count_label.setText("" if not items else "1 item" if items == 1 else f"{items} items")
        self.subtotal_label.setText(fmt(self.subtotal()))
        self.total_label.set_amount(total)
        self.done_button.setText(f"Charge {fmt(total)}  (F9)" if self.cart else "Charge")
        self.done_button.setEnabled(bool(self.cart))
        self.clear_button.setEnabled(bool(self.cart))

    def remove(self, line):
        self.cart = [x for x in self.cart if x is not line]
        if not self.cart:
            self.discount.setValue(0)  # or the next customer would get it
        self.draw_cart()

    def clear(self):
        self.cart = []
        self.discount.setValue(0)
        self.draw_cart()

    def complete(self):
        if not self.cart:
            return
        total = self.subtotal() - self.discount.paisa()
        if total < 0:
            raise POSError("Discount cannot be more than the bill.")
        cost = services.bill_cost(self.con, self.cart)
        if self.user["role"] == "owner" and total < cost and not confirm(
                self, "Selling at a loss", f"This sale loses {fmt(cost - total)}. Sell anyway?",
                "Sell at a loss"):
            return
        if not take_payment(self, total):
            return
        sale_id = services.complete_sale(self.con, self.cart, self.discount.paisa(), self.user["id"])
        self.clear()
        self.load_products()
        self.search.setFocus()
        motion.SaleDone(self.window(), fmt(total), f"Bill {sale_id} saved")
