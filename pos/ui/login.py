from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from .. import APP_NAME, services
from . import motion, theme
from .common import label, page, button
from .settings import pin_box


class LoginDialog(QDialog):
    """On the first run it creates the owner account instead."""

    def __init__(self, con):
        super().__init__()
        self.con, self.user = con, None
        self.first_run = not con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        self.setWindowTitle(APP_NAME)
        self.setFixedWidth(700)
        self.setMinimumHeight(430)
        pane = QFrame(objectName="brandPane")
        pane.setFixedWidth(280)
        side = QVBoxLayout(pane)
        side.setContentsMargins(32, 36, 32, 32)
        logo = QLabel()
        logo.setPixmap(theme.icon("nav-sale-off").pixmap(44, 44))
        side.addWidget(logo)
        side.addStretch(1)
        side.addWidget(label(services.get_setting(con, "shop_name") or APP_NAME, "net", wrap=True))
        side.addWidget(label("Sales, stock and profit", "quiet", wrap=True))
        form = QWidget()
        both = QHBoxLayout(self)
        both.setContentsMargins(0, 0, 0, 0)
        both.setSpacing(0)
        both.addWidget(pane)
        both.addWidget(form, 1)
        layout = page(form, (40, 32, 40, 32))
        layout.setSpacing(6)
        layout.addStretch(1)
        layout.addWidget(label("Create the owner account" if self.first_run else "Log in", "net",
                               wrap=True))
        layout.addSpacing(10)
        self.pin = pin_box()

        def field(text, widget):
            caption = label(text)
            caption.setBuddy(widget)
            layout.addWidget(caption)
            layout.addWidget(widget)
            layout.addSpacing(8)

        if self.first_run:
            self.name, self.repeat = QLineEdit(), pin_box()
            field("Your name", self.name)
            field("PIN (4 to 8 digits)", self.pin)
            field("PIN again", self.repeat)
            layout.addWidget(label("Remember this PIN. It cannot be recovered.", "muted"))
        else:
            self.users = QComboBox()
            for u in con.execute("SELECT id, name FROM users WHERE active=1 ORDER BY id"):
                self.users.addItem(u["name"], u["id"])
            field("User", self.users)
            field("PIN", self.pin)
            self.pin.setFocus()
        self.error = label(kind="error", wrap=True)
        self.error.hide()
        layout.addWidget(self.error)
        layout.addSpacing(8)
        ok = button("Create account" if self.first_run else "Log in", self.submit, "large")
        ok.setDefault(True)
        layout.addWidget(ok)
        layout.addStretch(1)

    def showEvent(self, event):
        super().showEvent(event)
        if QGuiApplication.platformName() in ("windows", "xcb"):  # others cannot fade windows
            self.setWindowOpacity(0)
            motion.animate(self, "appear", 0, 1, 260, self.setWindowOpacity)

    def warn(self, text):
        self.error.setText(text)
        self.error.show()

    def submit(self):
        if self.first_run:
            if self.pin.text() != self.repeat.text():
                return self.warn("The two PINs do not match.")
            try:
                services.add_user(self.con, self.name.text(), self.pin.text(), "owner")
            except services.POSError as exc:
                return self.warn(str(exc))
            user_id = self.con.execute("SELECT id FROM users").fetchone()[0]
        else:
            user_id = self.users.currentData()
        try:
            self.user = services.login(self.con, user_id, self.pin.text())
        except services.POSError as exc:  # locked after too many tries
            return self.warn(str(exc))
        if self.user:
            return self.accept()
        self.pin.clear()
        self.pin.setFocus()
        self.warn("Wrong PIN. Try again.")
        motion.shake(self.pin)
