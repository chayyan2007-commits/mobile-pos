import sqlite3
import sys
import traceback

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication

from pos import APP_NAME, db, services
from pos.ui import theme
from pos.ui.common import message
from pos.ui.login import LoginDialog
from pos.ui.main_window import MainWindow


def show_error(kind, value, trace):
    if issubclass(kind, KeyboardInterrupt):  # Ctrl+C in the terminal
        QApplication.quit()
        return
    if issubclass(kind, services.POSError):
        message(QApplication.activeWindow(), "Please check", str(value))
        return
    text = "".join(traceback.format_exception(kind, value, trace))
    with open(db.data_dir() / "errors.log", "a", encoding="utf-8") as log:
        log.write(f"{services.now()}\n{text}\n")
    message(QApplication.activeWindow(), "Error", f"Something went wrong and was not saved.\n{value}\n\n"
            f"Details are in {db.data_dir() / 'errors.log'}")


def safe_backup(con, folder):
    """A full or broken disk must not stop the shop from selling."""
    try:
        db.daily_backup(con, folder)
    except (OSError, sqlite3.Error) as exc:
        message(None, "Backup failed", f"Today's backup could not be saved: {exc}")


def main():
    app = QApplication(sys.argv)
    theme.apply(app)
    sys.excepthook = show_error

    lock = QLockFile(str(db.data_dir() / "app.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        message(None, APP_NAME, f"{APP_NAME} is already open.")
        return 0

    con = db.connect(db.data_dir() / "pos.db")
    backups = db.data_dir() / "backups"
    try:
        while True:
            login = LoginDialog(con)
            if not login.exec():
                return 0
            safe_backup(con, backups)
            if services.clock_is_behind(con):
                message(None, "Check the PC clock", "The date or time of this PC is wrong: a saved bill has"
                        " a later date. Correct it before selling, or the reports will be wrong.")
            window = MainWindow(con, login.user)
            window.show()
            app.exec()
            safe_backup(con, backups)
            logged_out = window.logged_out
            window.deleteLater()
            if not logged_out:
                return 0
    finally:
        con.close()


if __name__ == "__main__":
    sys.exit(main())
