from PySide6.QtWidgets import QFormLayout, QLineEdit, QWidget

from .. import services
from ..services import fmt
from . import theme
from .common import Badge, PeriodPicker, Table, button, dialog, label, page, row


class HistoryTab(QWidget):
    def __init__(self, con, user):
        super().__init__()
        self.con, self.sales = con, {}
        self.period = PeriodPicker()
        self.period.changed.connect(self.refresh)
        self.count = label(kind="muted")
        self.bills = Table(["Bill", "Date", "Sold by", "Items", "Status", "Discount", "Total"], 3,
                           right=(5, 6), empty="No bills in this period.")
        self.title = label(kind="heading")
        self.reason = label(kind="muted")
        self.cancel_button = button("Cancel bill", self.cancel, "danger")
        self.details = Table(["Item", "IMEI", "Qty", "Price", "Discount", "Profit"],
                             right=(2, 3, 4, 5), empty="Select a bill above to see its items.")
        self.details.setSelectionMode(Table.NoSelection)
        self.bills.selectionModel().selectionChanged.connect(lambda *_: self.show_details())

        layout = page(self)
        layout.addLayout(row(self.period, 1, self.count))
        layout.addWidget(self.bills, 3)
        layout.addSpacing(8)
        layout.addLayout(row(self.title, self.reason, 1, self.cancel_button))
        layout.addWidget(self.details, 2)

    def refresh(self):
        sales = services.list_sales(self.con, *self.period.range())
        self.sales = {s["id"]: s for s in sales}
        self.bills.fill(
            [[s["id"], services.time_label(s["created_at"]), s["user_name"] or "", s["items"],
              Badge("Cancelled", theme.BAD) if s["cancelled_at"] else Badge("Sold", theme.GOOD), fmt(s["discount"]),
              fmt(s["total"])] for s in sales],
            ids=[s["id"] for s in sales],
            muted=[r for r, s in enumerate(sales) if s["cancelled_at"]])
        kept = [s for s in sales if not s["cancelled_at"]]
        bills = "1 bill" if len(kept) == 1 else f"{len(kept)} bills"
        self.count.setText(f"{bills}, {fmt(sum(s['total'] for s in kept))}")
        self.show_details()

    def show_details(self):
        items, sale = [], None
        if self.bills.has_selection():
            sale = self.sales[self.bills.selected_id()]
            items = services.sale_items(self.con, sale["id"])
        self.title.setText(f"Bill {sale['id']}" if sale else "Bill details")
        cancelled = sale and sale["cancelled_at"]
        self.reason.setText(f"Cancelled {services.time_label(cancelled)}. {sale['cancel_reason']}"
                            if cancelled else "")
        self.cancel_button.setEnabled(bool(sale and not cancelled))
        self.details.fill(
            [[i["name"], i["imei"] or "", i["qty"], fmt(i["unit_price"]), fmt(i["discount"]),
              fmt(i["qty"] * (i["unit_price"] - i["unit_cost"]) - i["discount"])] for i in items])

    def cancel(self):
        sale_id = self.bills.selected_id("Select a bill.")
        reason = QLineEdit(placeholderText="Customer returned it, wrong item")
        form = QFormLayout()
        form.setSpacing(10)
        form.addRow(label(f"Cancel the whole of bill {sale_id}? Its items go back into stock.",
                          wrap=True))
        form.addRow("Reason", reason)
        if dialog(self, "Cancel bill", form,
                  lambda: services.cancel_sale(self.con, sale_id, reason.text()), "Cancel bill"):
            self.refresh()
