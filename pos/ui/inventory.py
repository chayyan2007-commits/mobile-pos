from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QLineEdit, QPlainTextEdit,
                               QSpinBox, QWidget)

from .. import services
from ..services import POSError, fmt
from . import theme
from .common import Badge, MoneyBox, Table, button, confirm, dialog, label, page, row


class InventoryTab(QWidget):
    def __init__(self, con, user):
        super().__init__()
        self.con, self.user = con, user
        self.search = QLineEdit(placeholderText="Search by name, brand or category")
        self.search.setClearButtonEnabled(True)
        self.low_only = QCheckBox("Low stock only")
        self.search.textChanged.connect(lambda _: self.refresh())
        self.low_only.toggled.connect(lambda _: self.refresh())
        self.table = Table(["Product", "Brand", "Category", "Status", "Cost", "Sale price", "Stock"],
                           right=(4, 5, 6))
        self.table.doubleClicked.connect(lambda *_: self.edit())
        self.value_label = label(kind="muted")

        layout = page(self)
        layout.addLayout(row(self.search, self.low_only, button("Add stock", self.add_stock, "success"),
                             button("New product", self.new, "primary")))
        layout.addWidget(self.table)
        layout.addLayout(row(button("Edit", self.edit, "success"), button("Remove stock", self.remove_stock, "warn"),
                             button("Delete product", self.delete, "danger"), 1, self.value_label))

    def refresh(self):
        found = services.list_products(self.con, self.search.text(),
                                       low_only=self.low_only.isChecked())
        self.table.empty = ("No product matches." if self.search.text() or self.low_only.isChecked()
                            else "No products yet. Press New product to add the first one.")
        self.table.fill([[p["name"], p["brand"], p["category"], self.status(p), fmt(p["cost_price"]),
                          fmt(p["sale_price"]), p["stock"]] for p in found],
                        ids=[p["id"] for p in found])
        value = round(services.stock_value(self.con) / 100) * 100
        low = len(services.list_products(self.con, low_only=True))
        self.value_label.setText(f"{low} low on stock.  Stock value at cost: {fmt(value)}")

    @staticmethod
    def status(p):
        if not p["stock"]:
            return Badge("Out of stock", theme.BAD)
        low = p["stock"] <= p["low_stock"]
        return Badge("Low stock", theme.WARN) if low else Badge("In stock", theme.GOOD)

    def selected(self):
        return services.get_product(self.con, self.table.selected_id("Select a product."))

    def new(self):
        self.product_form(None)

    def edit(self):
        self.product_form(self.selected())

    def product_form(self, p):
        name = QLineEdit(p["name"] if p else "")
        brand = QLineEdit(p["brand"] if p else "")
        category = QComboBox(editable=True)
        defaults = ["Mobile Phone", "Charger", "Cable", "Handsfree", "Cover", "Protector",
                    "Battery", "Memory Card"]
        category.addItems(sorted(set(defaults) | set(services.categories(self.con))))
        category.setCurrentText(p["category"] if p else "")
        cost = MoneyBox(p["cost_price"] if p else 0)
        price = MoneyBox(p["sale_price"] if p else 0)
        low = QSpinBox(maximum=100000)
        low.setValue(p["low_stock"] if p else 2)
        imei = QCheckBox("Track each unit by IMEI (mobile phones)")
        imei.setChecked(bool(p and p["track_imei"]))
        form = QFormLayout()
        form.setSpacing(10)
        for text, widget in [("Name", name), ("Brand", brand), ("Category", category),
                              ("Cost price", cost), ("Sale price", price),
                              ("Low stock warning at", low), ("", imei)]:
            form.addRow(text, widget)
        if p is None:
            form.addRow(label("Next, use Add stock to enter the quantity.", "muted"))

        # Each phone keeps the cost it was bought at, so an average must not be edited here.
        fixed_cost = bool(p and p["track_imei"] and p["stock"])
        cost.setEnabled(not fixed_cost)
        if fixed_cost:
            form.addRow(label("Cost is the average of the phones in stock.", "muted"))
        shown_cost = cost.paisa()

        def save():
            unchanged = p and cost.paisa() == shown_cost  # the box shows whole rupees only
            services.save_product(
                self.con, p["id"] if p else None, name=name.text(), brand=brand.text(),
                category=category.currentText(), cost_price=p["cost_price"] if unchanged else cost.paisa(), sale_price=price.paisa(),
                low_stock=low.value(), track_imei=imei.isChecked())

        if dialog(self, "Edit product" if p else "New product", form, save, "Save product"):
            self.refresh()

    def add_stock(self):
        p = self.selected()
        cost = MoneyBox(p["cost_price"])
        qty = QSpinBox(minimum=1, maximum=100000)
        imeis = QPlainTextEdit()
        form = QFormLayout()
        form.setSpacing(10)
        form.addRow(label(p["name"], "heading"))
        form.addRow(label(f"{p['stock']} in stock now", "muted"))
        form.addRow("Cost per unit", cost)
        if p["track_imei"]:
            form.addRow("IMEIs\n(one per line)", imeis)
        else:
            form.addRow("Quantity", qty)

        def save():
            services.add_stock(self.con, p["id"], qty.value(), cost.paisa(), self.user["id"],
                               imeis.toPlainText().split())

        if dialog(self, "Add stock", form, save, "Add stock"):
            self.refresh()

    def remove_stock(self):
        p = self.selected()
        if not p["stock"]:
            raise POSError("This product has no stock.")
        kind = QComboBox()
        kind.addItem("Damaged or lost (counts as a loss)", True)
        kind.addItem("Wrong entry (no loss)", False)
        note = QLineEdit(placeholderText="Optional")
        qty = QSpinBox(minimum=1, maximum=p["stock"])
        imei = QComboBox()
        for unit in services.available_imeis(self.con, p["id"]):
            imei.addItem(unit["imei"], unit["id"])
        form = QFormLayout()
        form.setSpacing(10)
        form.addRow(label(p["name"], "heading"))
        form.addRow(label("This is not a sale.", "muted"))
        form.addRow(*(("IMEI", imei) if p["track_imei"] else ("Quantity", qty)))
        form.addRow("Reason", kind)
        form.addRow("Note", note)

        def save():
            services.remove_stock(self.con, p["id"], qty.value(), note.text(), self.user["id"],
                                  imei.currentData(), kind.currentData())

        if dialog(self, "Remove stock", form, save, "Remove stock"):
            self.refresh()

    def delete(self):
        p = self.selected()
        if confirm(self, "Delete product", f"Delete {p['name']}? Old bills are kept.",
                   "Delete product"):
            services.delete_product(self.con, p["id"])
            self.refresh()
