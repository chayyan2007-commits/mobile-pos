from PySide6.QtWidgets import QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QWidget

from .. import db, services
from .common import Table, button, confirm, dialog, label, message, page, row


def pin_box():
    return QLineEdit(echoMode=QLineEdit.Password, maxLength=8)


class SettingsTab(QWidget):
    def __init__(self, con, user):
        super().__init__()
        self.con, self.user = con, user
        content = QWidget()
        content.setMaximumWidth(720)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(content, 1)
        outer.addStretch(0)
        layout = page(content)

        layout.addWidget(label("Shop name", "heading"))
        self.shop_name = QLineEdit(services.get_setting(con, "shop_name"),
                                   placeholderText="Shown at the top of the window")
        self.shop_name.returnPressed.connect(self.save_name)
        layout.addLayout(row(self.shop_name, button("Save name", self.save_name, "success")))

        layout.addSpacing(20)
        layout.addLayout(row(label("Users", "heading"), 1, button("Add user", self.add_user, "primary")))
        self.users = Table(["Name", "Role", "Status"])
        self.users.selectionModel().selectionChanged.connect(lambda *_: self.update_buttons())
        layout.addWidget(self.users, 1)
        self.pin_button = button("Change PIN", self.change_pin, "primary")
        self.toggle_button = button("Disable user", self.toggle_user, "warn")
        layout.addLayout(row(self.pin_button, self.toggle_button, 1))

        layout.addSpacing(20)
        layout.addWidget(label("Backup", "heading"))
        layout.addWidget(label("The app saves a backup on this PC every day and keeps the last 30."
                               " Copy one to a USB drive every week in case the PC fails.", wrap=True))
        layout.addLayout(row(button("Back up to USB or folder", self.backup, "primary"),
                             button("Restore a backup", self.restore, "warn"), 1))
        layout.addWidget(label(f"Data folder: {db.data_dir()}", "muted", wrap=True))

    def refresh(self):
        users = self.con.execute("SELECT * FROM users ORDER BY name").fetchall()
        self.users.fill([[u["name"], u["role"].title(), "Active" if u["active"] else "Disabled"]
                         for u in users], ids=[u["id"] for u in users],
                        muted=[r for r, u in enumerate(users) if not u["active"]])
        self.update_buttons()

    def selected_user(self):
        return self.con.execute("SELECT * FROM users WHERE id=?",
                                (self.users.selected_id("Select a user."),)).fetchone()

    def update_buttons(self):
        chosen = self.users.has_selection()
        user = self.selected_user() if chosen else None
        self.pin_button.setEnabled(chosen)
        self.toggle_button.setEnabled(chosen and user["id"] != self.user["id"])
        self.toggle_button.setText("Enable user" if user and not user["active"] else "Disable user")

    def save_name(self):
        services.set_setting(self.con, "shop_name", self.shop_name.text().strip())
        self.window().update_title()
        self.window().toast.say("Shop name saved")

    def add_user(self):
        name, pin, role = QLineEdit(), pin_box(), QComboBox()
        role.addItem("Salesman (sale screen only)", "salesman")
        role.addItem("Owner (everything)", "owner")
        form = QFormLayout()
        form.setSpacing(10)
        form.addRow("Name", name)
        form.addRow("PIN (4 to 8 digits)", pin)
        form.addRow("Role", role)
        if dialog(self, "Add user", form, lambda: services.add_user(
                self.con, name.text(), pin.text(), role.currentData()), "Add user"):
            self.refresh()

    def change_pin(self):
        user = self.selected_user()
        pin = pin_box()
        form = QFormLayout()
        form.setSpacing(10)
        form.addRow(label(user["name"], "heading"))
        form.addRow("New PIN (4 to 8 digits)", pin)
        if dialog(self, "Change PIN", form,
                  lambda: services.set_pin(self.con, user["id"], pin.text()), "Change PIN"):
            self.window().toast.say(f"PIN changed for {user['name']}")

    def toggle_user(self):
        user = self.selected_user()
        services.set_user_active(self.con, user["id"], not user["active"])
        self.refresh()

    def backup(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose backup folder")
        if folder:
            message(self, "Backup saved", str(db.timestamped_backup(self.con, folder)))

    def restore(self):
        source, _ = QFileDialog.getOpenFileName(self, "Choose backup", "", "Backup (*.db)")
        if not source or not confirm(self, "Restore a backup",
                                     "All current data will be replaced by this backup.",
                                     "Replace all data"):
            return
        db.timestamped_backup(self.con, db.data_dir() / "backups", "before-restore")
        try:
            db.restore_from(self.con, source)
        except ValueError as exc:
            raise services.POSError(str(exc))
        message(self, "Backup restored", "The data was restored. Please log in again.")
        self.window().logout()
