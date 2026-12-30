from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QMainWindow, QSizePolicy,
                               QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from .. import APP_NAME, services
from . import motion, theme
from .common import button, label
from .history import HistoryTab
from .inventory import InventoryTab
from .reports import ReportsTab
from .sale import SaleTab
from .settings import SettingsTab


class MainWindow(QMainWindow):
    def __init__(self, con, user):
        super().__init__()
        self.con, self.user, self.logged_out = con, user, False
        pages = [("Sale", "sale", SaleTab)]
        if user["role"] == "owner":  # salesmen never see cost or profit
            pages += [("Inventory", "inventory", InventoryTab), ("Sales history", "history", HistoryTab),
                      ("Reports", "reports", ReportsTab), ("Settings", "settings", SettingsTab)]

        self.tabs = QStackedWidget()
        self.tabs.setContentsMargins(16, 16, 16, 16)
        self.shop = label()
        self.shop.setWordWrap(True)
        self.shop.setAlignment(Qt.AlignCenter)
        self.nav = QButtonGroup(self)
        self.navbar = motion.NavBar()
        links = QVBoxLayout(self.navbar)
        links.setContentsMargins(0, 0, 0, 0)
        links.setSpacing(6)

        rail = QFrame(objectName="rail")
        rail.setFixedWidth(112)
        side = QVBoxLayout(rail)
        side.setContentsMargins(8, 18, 8, 14)
        side.addWidget(self.shop)
        side.addSpacing(20)
        for i, (title, icon, cls) in enumerate(pages):
            screen = cls(con, user)
            if cls is not SaleTab:  # the sale screen lays out its own cards
                screen.setObjectName("card")
                screen.setAttribute(Qt.WA_StyledBackground)
            self.tabs.addWidget(screen)
            item = QToolButton()
            item.setText("History" if title == "Sales history" else title)
            item.setIcon(theme.nav_icon(icon))
            item.setIconSize(QSize(24, 24))
            item.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            item.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            item.setFocusPolicy(Qt.TabFocus)
            item.setCheckable(True)
            item.pressed.connect(lambda i=i: self.tabs.setCurrentIndex(i))  # not only on release
            self.nav.addButton(item, i)
            links.addWidget(item)
        side.addWidget(self.navbar)
        side.addStretch(1)
        who = label(f"{user['name']}", "who")
        who.setAlignment(Qt.AlignCenter)
        side.addWidget(who)
        side.addWidget(button("Log out", self.logout))
        self.nav.button(0).setChecked(True)
        self.navbar.select(self.nav.button(0))
        self.tabs.currentChanged.connect(self.show_page)

        body = QWidget(objectName="canvas")
        body.setAttribute(Qt.WA_StyledBackground)
        layout = QHBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(rail)
        layout.addWidget(self.tabs, 1)
        self.setCentralWidget(body)
        self.toast = motion.Toast(self)
        self.resize(1280, 760)
        self.update_title()

    def show_page(self, index):
        self.nav.button(index).setChecked(True)
        self.navbar.select(self.nav.button(index))
        self.tabs.currentWidget().setFocus()  # not left on the menu
        self.tabs.currentWidget().refresh()

    def update_title(self):
        name = services.get_setting(self.con, "shop_name")
        self.setWindowTitle(f"{name} - {APP_NAME}" if name else APP_NAME)
        self.shop.setText(name or APP_NAME)

    def logout(self):
        self.logged_out = True
        self.close()
