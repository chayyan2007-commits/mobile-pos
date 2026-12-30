from PySide6.QtWidgets import (QFormLayout, QFrame, QHBoxLayout, QLineEdit, QTabWidget, QWidget)

from .. import services
from ..services import fmt
from . import motion
from .common import (BarChart, MoneyBox, PeriodPicker, Table, button, confirm, date_box, dialog,
                     label, page, row)

PAGE = (0, 16, 0, 0)
FIGURES = [("revenue", "Sales"), ("profit", "Gross profit"), ("expenses", "Expenses"),
           ("losses", "Stock losses"),
           ("net", "Net profit"), ("units", "Items sold"), ("bills", "Bills")]
COUNTS = {"units", "bills"}


def shown(key, value):
    return f"{value:,}" if key in COUNTS else fmt(value)


class Metric(QFrame):
    """One figure, and how it moved against the same number of days before."""

    def __init__(self, title, less_is_better=False):
        super().__init__(objectName="metric")
        self.less_is_better = less_is_better
        layout = page(self, (16, 12, 16, 12))
        layout.setSpacing(2)
        layout.addWidget(label(title, "muted"))
        self.value = motion.CountLabel(objectName="figure")
        layout.addWidget(self.value)
        self.note = label(kind="muted")
        layout.addWidget(self.note)

    def show_data(self, now, before, money=True):
        if money:
            self.value.set_amount(now)
        else:
            self.value.setText(f"{now:,}")
        kind = "muted"
        if now == before:
            self.note.setText("No change")
        elif not before:
            self.note.setText("Was zero before")
        else:
            up = now > before
            self.note.setText(f"{'Up' if up else 'Down'} {abs(now - before) / abs(before):,.0%}")
            kind = "good" if up != self.less_is_better else "bad"
        self.note.setObjectName(kind)
        self.note.style().polish(self.note)


class SummaryPage(QWidget):
    def __init__(self, con):
        super().__init__()
        self.con = con
        self.period = PeriodPicker("This month")
        self.period.changed.connect(self.refresh)
        self.compared = label(kind="muted")
        self.metrics = {key: Metric(title, key in ("expenses", "losses"))
                        for key, title in FIGURES if key != "bills"}
        figures = QHBoxLayout()
        figures.setSpacing(10)
        for metric in self.metrics.values():
            figures.addWidget(metric)
        self.chart = BarChart()
        self.top = Table(["Product", "Category", "Qty sold", "Sales", "Profit"], right=(2, 3, 4),
                         empty="Nothing was sold in this period.")
        self.top.setSelectionMode(Table.NoSelection)
        layout = page(self, PAGE)
        layout.addLayout(row(self.period, 1, self.compared))
        layout.addLayout(figures)
        layout.addSpacing(4)
        layout.addWidget(label("Sales (Rs)", "heading"))
        layout.addWidget(self.chart, 1)
        layout.addWidget(label("Best sellers", "heading"))
        layout.addWidget(self.top, 1)

    def refresh(self):
        start, end = self.period.range()
        first, last = self.period.previous()
        now, before = services.summary(self.con, start, end), services.summary(self.con, first, last)
        self.compared.setText(f"Compared with {services.day_label(first)}" if first == last else
                              f"Compared with {services.day_label(first)} to {services.day_label(last)}")
        for key, metric in self.metrics.items():
            metric.show_data(now[key], before[key], money=key not in COUNTS)
        points = services.trend(self.con, start, end)
        self.chart.set_data([p[0] for p in points], [[p[1] for p in points]])
        self.top.fill([[p["name"], p["category"], p["units"], fmt(p["revenue"]), fmt(p["profit"])]
                       for p in services.top_products(self.con, start, end)])


class ComparePage(QWidget):
    def __init__(self, con):
        super().__init__()
        self.con = con
        self.first, self.second = PeriodPicker("Last month"), PeriodPicker("This month")
        self.first.changed.connect(self.refresh)
        self.second.changed.connect(self.refresh)
        self.totals = Table(["", "", "", "Change"], right=(1, 2, 3))
        self.products = Table(["Product", "", "", "Change"], right=(1, 2, 3),
                              empty="Nothing was sold in either period.")
        for t in (self.totals, self.products):
            t.setSelectionMode(Table.NoSelection)
        self.totals.verticalHeader().setDefaultSectionSize(34)
        self.chart = BarChart()
        upper = QHBoxLayout()
        upper.setSpacing(28)
        upper.addWidget(self.totals, 6)
        upper.addWidget(self.chart, 5)
        layout = page(self, PAGE)
        layout.addLayout(row(self.first, 1))
        layout.addLayout(row(self.second, 1))
        layout.addLayout(upper)
        layout.addSpacing(8)
        layout.addWidget(label("Quantity sold by product", "heading"))
        layout.addWidget(self.products, 1)

    def refresh(self):
        ranges = [self.first.range(), self.second.range()]
        titles = [self.first.title(), self.second.title()]
        for t in (self.totals, self.products):
            for c, title in enumerate(titles, start=1):
                t.set_header(c, title)
        a, b = (services.summary(self.con, *r) for r in ranges)
        rows = []
        for key, title in FIGURES:
            diff = b[key] - a[key]
            percent = f" ({diff / abs(a[key]):+,.0%})" if a[key] and diff else ""
            change = ("+" if diff > 0 else "") + shown(key, diff) + percent if diff else "Same"
            rows.append([title, shown(key, a[key]), shown(key, b[key]), change])
        self.totals.fill(rows)
        self.totals.fit()
        keys = ["revenue", "profit", "expenses", "net"]
        self.chart.set_data([dict(FIGURES)[k] for k in keys],
                            [[a[k] for k in keys], [b[k] for k in keys]], titles)
        titles, sold = {}, [{}, {}]
        for counts, r in zip(sold, ranges):
            for p in services.top_products(self.con, *r, limit=-1):
                titles[p["id"]] = " ".join(filter(None, [p["brand"], p["name"]]))
                counts[p["id"]] = p["units"]
        pairs = [(titles[i], sold[0].get(i, 0), sold[1].get(i, 0)) for i in titles]
        pairs.sort(key=lambda x: (-max(x[1], x[2]), x[0]))
        self.products.fill([[n, a, b, f"{b - a:+d}" if a != b else "Same"] for n, a, b in pairs])


class ExpensesPage(QWidget):
    def __init__(self, con):
        super().__init__()
        self.con = con
        self.period = PeriodPicker("This month")
        self.period.changed.connect(self.refresh)
        self.table = Table(["Date", "Description", "Amount"], 1, right=(2,),
                           empty="No expenses in this period. Add rent, electricity or salaries to see"
                                 " the real net profit.")
        self.total = label(kind="heading")
        layout = page(self, PAGE)
        layout.addLayout(row(self.period, 1, button("Add expense", self.add, "primary")))
        layout.addWidget(self.table)
        layout.addLayout(row(button("Delete expense", self.delete, "danger"), 1, self.total))

    def refresh(self):
        items = services.list_expenses(self.con, *self.period.range())
        self.table.fill([[services.day_label(services.date.fromisoformat(e["day"])), e["description"],
                          fmt(e["amount"])] for e in items], ids=[e["id"] for e in items])
        self.total.setText(f"Total {fmt(sum(e['amount'] for e in items))}")

    def add(self):
        day, amount = date_box(), MoneyBox()
        text = QLineEdit(placeholderText="Rent, electricity, salary")
        form = QFormLayout()
        form.setSpacing(10)
        form.addRow("Date", day)
        form.addRow("Description", text)
        form.addRow("Amount", amount)
        if dialog(self, "Add expense", form, lambda: services.add_expense(
                self.con, day.date().toPython(), text.text(), amount.paisa()), "Add expense"):
            self.refresh()

    def delete(self):
        expense_id = self.table.selected_id("Select an expense.")
        if confirm(self, "Delete expense", "Delete this expense?", "Delete expense"):
            services.delete_expense(self.con, expense_id)
            self.refresh()


class ReportsTab(QWidget):
    def __init__(self, con, user):
        super().__init__()
        self.tabs = QTabWidget()
        for title, cls in [("Summary", SummaryPage), ("Compare", ComparePage),
                           ("Expenses", ExpensesPage)]:
            self.tabs.addTab(cls(con), title)
        self.tabs.currentChanged.connect(lambda _: self.refresh())
        page(self, (24, 4, 24, 16)).addWidget(self.tabs)

    def refresh(self):
        self.tabs.currentWidget().refresh()
