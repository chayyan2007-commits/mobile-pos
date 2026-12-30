"""Colours and style of the whole app: deep petrol green, white, and quiet tints."""
from pathlib import Path

from PySide6.QtCore import QLocale
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPalette

ASSETS = Path(__file__).parent / "assets"

BRAND = "#12393a"        # side menu
ACCENT = "#0d7567"       # main action, focus, charts
ACCENT_PALE = "#a9d3cb"  # the earlier period in charts
INK = "#17211f"          # text
MUTED = "#586662"        # secondary text
FIELD = "#84918d"        # borders of things you can type in or press
LINE = "#e0e6e4"         # separators
PANEL = "#f1f4f3"        # quiet fill
SELECT = "#e1f0ed"       # selected row
CANVAS = "#edf1f0"       # behind the cards
PAPER = "#ffffff"

# One strong colour for the main action; the rest are tints: text, background, hover, pressed.
BUTTONS = {
    "primary": (PAPER, ACCENT, "#0a6155", "#084f45"),        # add, save, confirm
    "large": (PAPER, ACCENT, "#0a6155", "#084f45"),          # charge, log in
    "success": ("#085a4e", "#d6ebe7", "#c2e0da", "#aed4cc"),  # stock in, save
    "warn": ("#7a4300", "#fbeacb", "#f6dcae", "#efcd92"),     # take care
    "danger": ("#98231a", "#f9e1de", "#f3cbc6", "#ebb5ae"),   # removes something
    "destroy": (PAPER, "#b3261e", "#961f18", "#7c1913"),      # the last click before removing
}

# Status words in tables: (text, background)
GOOD, WARN, BAD = ("#085a4e", "#d6ebe7"), ("#7a4300", "#fbeacb"), ("#98231a", "#f9e1de")

# Product initials, one pair per category: (background, text)
PLAIN = ("#e6eae9", "#66736f")
CATEGORY = (("#d5ebe6", "#0b5c50"), ("#dfe3f5", "#36438f"), ("#f6e6c5", "#7a4a00"),
            ("#efdcec", "#7a2f6e"), ("#f7ddd5", "#8f3a20"), ("#d6e8f4", "#1d5a80"),
            ("#e6ead0", "#525d14"), ("#f8dbe3", "#932a4c"), ("#dde4e8", "#3f525c"),
            ("#e6def5", "#593a94"))


def category_colors(names):
    return {name: CATEGORY[i % len(CATEGORY)] for i, name in enumerate(names)}


def blend(a, b, t):
    a, b = QColor(a), QColor(b)
    return QColor.fromRgbF(*(x + (y - x) * t for x, y in zip(a.getRgbF()[:3], b.getRgbF()[:3])))


def button_style():
    rules = []
    for kind, (text, normal, hover, pressed) in BUTTONS.items():
        big = " font-size: 16px; min-height: 50px;" if kind == "large" else ""
        inner = 48 if kind == "large" else 32
        rules.append(f"""
QPushButton#{kind} {{ background: {normal}; color: {text}; border: 1px solid {normal}; font-weight: 700;{big} }}
QPushButton#{kind}:hover {{ background: {hover}; border-color: {hover}; }}
QPushButton#{kind}:pressed {{ background: {pressed}; border-color: {pressed}; }}
QPushButton#{kind}:focus {{ border: 2px solid {INK}; padding: 0 15px; min-height: {inner}px; }}
QPushButton#{kind}:disabled {{ background: {LINE}; border-color: {LINE}; color: #66736f; }}""")
    return "".join(rules)


STYLE = """
* { font-size: 14px; color: %INK%; }
QMainWindow, QDialog { background: %PAPER%; }
QToolTip { background: %INK%; color: %PAPER%; border: none; padding: 5px 8px; }

#rail { background: %BRAND%; }
#rail QLabel { color: %PAPER%; font-size: 14px; font-weight: 700; }
#rail QLabel#who { color: #a9c6c1; font-weight: 400; }
#rail QToolButton { background: transparent; color: #b9d1cd; border: 1px solid transparent;
                    border-radius: 12px; padding: 9px 0 7px 0; font-size: 12px; }
#rail QToolButton:hover { color: %PAPER%; background: rgba(255, 255, 255, 28); }
#rail QToolButton:focus { border-color: #7fa39d; }
#rail QToolButton:checked { background: transparent; border-color: transparent; color: %BRAND%; font-weight: 700; }
#rail QPushButton { background: transparent; color: #d5e3e0; border: 1px solid #40625f; padding: 0; }
#rail QPushButton:hover { background: #1f4b4b; color: %PAPER%; }

QScrollArea, TileGrid { background: transparent; border: none; }
#chips QScrollBar:horizontal { height: 7px; }
#chips QScrollBar::handle { margin: 2px 0; border-radius: 1px; }
QScrollArea > QWidget > QWidget { background: transparent; }
QLineEdit#search { min-height: 44px; max-height: 44px; font-size: 15px; border-radius: 12px; }
QLineEdit#search:focus { min-height: 42px; max-height: 42px; }
QPushButton#chip { border-radius: 17px; min-height: 32px; border-color: #c9d3d0; }
QPushButton#chip:hover { border-color: %ACCENT%; background: %PAPER%; }
QPushButton#chip:checked { background: %BRAND%; border-color: %BRAND%; color: %PAPER%; font-weight: 700; }
#due { font-size: 40px; font-weight: 700; }
#metric { background: %PAPER%; border: 1px solid %LINE%; border-radius: 12px; }
#figure { font-size: 23px; font-weight: 700; }
#good { color: #085a4e; font-weight: 700; }
#bad { color: #98231a; font-weight: 700; }
#canvas { background: %CANVAS%; }
#brandPane { background: %BRAND%; }
#brandPane QLabel { color: %PAPER%; }
#brandPane QLabel#quiet { color: #b9d1cd; }
#card { background: %PAPER%; border: 1px solid %LINE%; border-radius: 14px; }
#toast { background: %BRAND%; color: %PAPER%; border-radius: 21px; padding: 0 22px;
         min-height: 42px; font-weight: 700; }

#panel { background: %PANEL%; border: none; border-radius: 12px; }
#heading { font-size: 17px; font-weight: 700; }
#muted { color: %MUTED%; }
#strong { font-weight: 700; }
#total { font-size: 34px; font-weight: 700; }
#net { font-size: 24px; font-weight: 700; }
#error { font-weight: 700; color: #98231a; background: #f9e1de; border-radius: 9px; padding: 9px 12px; }
#rule { background: %LINE%; border: none; max-height: 1px; min-height: 1px; }

QPushButton { background: %PAPER%; border: 1px solid %FIELD%; border-radius: 9px;
              padding: 0 16px; min-height: 34px; }
QPushButton:hover { background: %PANEL%; border-color: %ACCENT%; }
QPushButton:pressed { background: %SELECT%; }
QPushButton:focus { border: 2px solid %ACCENT%; padding: 0 15px; min-height: 32px; }
QPushButton:disabled { color: #66736f; border-color: %LINE%; background: %PANEL%; }
%BUTTONS%
QPushButton#icon { padding: 0; min-height: 30px; min-width: 30px; max-width: 30px; }
QPushButton#icon:focus { padding: 0; min-height: 28px; min-width: 28px; }
QPushButton#bare { padding: 0; min-height: 30px; min-width: 30px; max-width: 30px;
                   border: 1px solid transparent; background: transparent; }
QPushButton#bare:hover { background: #f9e1de; }
QPushButton#bare:focus { border-color: %ACCENT%; }

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QPlainTextEdit, QListWidget {
    background: %PAPER%; border: 1px solid %FIELD%; border-radius: 9px; padding: 0 9px;
    selection-background-color: %ACCENT%; selection-color: %PAPER%; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit { min-height: 34px; max-height: 34px; }
QLineEdit, QPlainTextEdit { placeholder-text-color: #66736f; }
QPlainTextEdit { padding: 6px; }
QListWidget { padding: 2px; outline: none; }
QListWidget::item { min-height: 34px; padding: 0 8px; }
QListWidget::item:selected { background: %ACCENT%; color: %PAPER%; }
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QDateEdit:hover {
    border-color: %ACCENT%; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus {
    border: 2px solid %ACCENT%; padding: 0 8px; min-height: 32px; max-height: 32px; }
QPlainTextEdit:focus { border: 2px solid %ACCENT%; padding: 5px; }
QListWidget:focus { border: 2px solid %ACCENT%; padding: 1px; }
QComboBox::drop-down, QDateEdit::drop-down { border: none; width: 28px; }
QComboBox::down-arrow, QDateEdit::down-arrow { image: url("%ASSETS%/down.svg"); width: 14px; height: 14px; }
QComboBox QAbstractItemView { background: %PAPER%; border: 1px solid %FIELD%; outline: none;
    selection-background-color: %ACCENT%; selection-color: %PAPER%; }
QComboBox QAbstractItemView::item { min-height: 32px; padding: 0 8px; }
QSpinBox::up-button, QSpinBox::down-button { border: none; width: 22px; background: transparent; }
QSpinBox::up-arrow { image: url("%ASSETS%/up.svg"); width: 12px; height: 12px; }
QSpinBox::down-arrow { image: url("%ASSETS%/down.svg"); width: 12px; height: 12px; }

QCheckBox { spacing: 8px; min-height: 34px; }
QCheckBox::indicator { width: 18px; height: 18px; border: 1px solid %FIELD%; border-radius: 5px;
                       background: %PAPER%; }
QCheckBox::indicator:hover, QCheckBox::indicator:focus { border-color: %ACCENT%; }
QCheckBox::indicator:checked { background: %ACCENT%; border-color: %ACCENT%; image: url("%ASSETS%/check.svg"); }
QCheckBox:focus { font-weight: 700; }

QTableView { background: transparent; border: none; outline: none; }
QTableView::item { border-bottom: 1px solid %LINE%; padding: 0 10px; }
QTableView::item:selected { background: %SELECT%; color: %INK%; }
QHeaderView { background: transparent; border: none; }
QHeaderView::section { background: transparent; color: %MUTED%; border: none;
                       border-bottom: 1px solid #b9c5c2; padding: 0 13px; height: 34px;
                       font-size: 13px; }

QTabWidget::pane { border: none; border-top: 1px solid %LINE%; }
QTabBar { background: transparent; }
QTabBar::tab { background: transparent; color: %MUTED%; border: none; border-bottom: 2px solid transparent;
               padding: 12px 4px 10px 4px; margin-right: 24px; }
QTabBar::tab:hover { color: %INK%; }
QTabBar::tab:focus { color: %INK%; border-bottom-color: %FIELD%; }
QTabBar::tab:selected { color: %ACCENT%; border-bottom-color: %ACCENT%; font-weight: 700; }

QScrollBar:vertical { background: transparent; width: 12px; margin: 0; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 0; }
QScrollBar::handle { background: #bcc8c5; border-radius: 4px; margin: 2px; min-height: 32px; min-width: 32px; }
QScrollBar::handle:hover { background: #84918d; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
"""


def icon(name):
    return QIcon(str(ASSETS / f"{name}.svg"))


def nav_icon(name):
    """Pale on the menu, dark once the white pill is behind it."""
    result = QIcon()
    result.addFile(str(ASSETS / f"nav-{name}-off.svg"), state=QIcon.Off)
    result.addFile(str(ASSETS / f"nav-{name}-on.svg"), state=QIcon.On)
    return result


def apply(app):
    """Same look on every PC, even when the system uses a dark theme or another language."""
    QLocale.setDefault(QLocale(QLocale.English, QLocale.Pakistan))
    app.setStyle("Fusion")
    loaded = QFontDatabase.addApplicationFont(str(ASSETS / "Inter.ttf"))
    if loaded >= 0:  # same letters on Linux and Windows
        app.setFont(QFont(QFontDatabase.applicationFontFamilies(loaded)[0]))
    palette = QPalette()
    for role, color in [(QPalette.Window, PAPER), (QPalette.WindowText, INK), (QPalette.Base, PAPER),
                        (QPalette.AlternateBase, PANEL), (QPalette.Text, INK), (QPalette.Button, PAPER),
                        (QPalette.ButtonText, INK), (QPalette.Highlight, ACCENT),
                        (QPalette.HighlightedText, PAPER), (QPalette.PlaceholderText, "#66736f"),
                        (QPalette.Link, ACCENT), (QPalette.Accent, ACCENT)]:
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    style = STYLE.replace("%BUTTONS%", button_style()).replace("%ASSETS%", ASSETS.as_posix())
    for name in ("BRAND", "ACCENT", "INK", "MUTED", "FIELD", "LINE", "PANEL", "SELECT", "CANVAS", "PAPER"):
        style = style.replace(f"%{name}%", globals()[name])
    app.setStyleSheet(style)
    app.setWindowIcon(icon("app"))
