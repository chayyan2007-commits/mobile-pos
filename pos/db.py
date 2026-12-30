"""Database location, schema, transactions and backups."""
import os
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from . import APP_NAME, DATA_FOLDER

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    role TEXT NOT NULL CHECK(role IN ('owner','salesman')),
    pin_hash BLOB NOT NULL, salt BLOB NOT NULL, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS products(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, brand TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '', cost_price INTEGER NOT NULL CHECK(cost_price >= 0),
    sale_price INTEGER NOT NULL CHECK(sale_price >= 0),
    stock INTEGER NOT NULL DEFAULT 0 CHECK(stock >= 0),
    low_stock INTEGER NOT NULL DEFAULT 2, track_imei INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS imeis(
    id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id),
    imei TEXT NOT NULL UNIQUE, cost INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'in_stock' CHECK(status IN ('in_stock','sold','removed')));
CREATE TABLE IF NOT EXISTS stock_moves(
    id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id),
    qty INTEGER NOT NULL, unit_cost INTEGER NOT NULL, note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL, user_id INTEGER REFERENCES users(id));
CREATE TABLE IF NOT EXISTS sales(
    id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, user_id INTEGER REFERENCES users(id),
    discount INTEGER NOT NULL, total INTEGER NOT NULL,
    cancelled_at TEXT, cancel_reason TEXT);
CREATE TABLE IF NOT EXISTS sale_items(
    id INTEGER PRIMARY KEY, sale_id INTEGER NOT NULL REFERENCES sales(id),
    product_id INTEGER NOT NULL REFERENCES products(id), name TEXT NOT NULL,
    qty INTEGER NOT NULL CHECK(qty > 0), unit_price INTEGER NOT NULL,
    unit_cost INTEGER NOT NULL, discount INTEGER NOT NULL DEFAULT 0,
    imei_id INTEGER REFERENCES imeis(id));
CREATE TABLE IF NOT EXISTS expenses(
    id INTEGER PRIMARY KEY, day TEXT NOT NULL, description TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK(amount > 0));
CREATE INDEX IF NOT EXISTS idx_sales_date ON sales(created_at);
CREATE INDEX IF NOT EXISTS idx_items_sale ON sale_items(sale_id);
CREATE INDEX IF NOT EXISTS idx_items_imei ON sale_items(imei_id);
CREATE INDEX IF NOT EXISTS idx_imeis_product ON imeis(product_id, status);
CREATE INDEX IF NOT EXISTS idx_moves_date ON stock_moves(created_at);
CREATE INDEX IF NOT EXISTS idx_expenses_day ON expenses(day);
"""

TABLES = {"users", "settings", "products", "imeis", "stock_moves", "sales", "sale_items", "expenses"}
KEEP_BACKUPS = 30


def data_dir() -> Path:
    """Data lives outside the program so replacing the exe never deletes it."""
    override = os.environ.get("POS_DATA_DIR")
    if override:
        path = Path(override)
    elif sys.platform == "win32":
        path = Path(os.environ.get("LOCALAPPDATA", Path.home())) / DATA_FOLDER
    else:
        path = Path.home() / ".local" / "share" / DATA_FOLDER
    path.mkdir(parents=True, exist_ok=True)
    return path


def connect(path) -> sqlite3.Connection:
    con = sqlite3.connect(path, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA synchronous = FULL")
    prepare(con)
    return con


def prepare(con):
    """Create missing tables and bring data from older versions up to date."""
    con.executescript(SCHEMA)
    if "loss" not in {r[1] for r in con.execute("PRAGMA table_info(stock_moves)")}:
        con.execute("ALTER TABLE stock_moves ADD COLUMN loss INTEGER NOT NULL DEFAULT 0")
    con.execute("UPDATE products SET cost_price=(SELECT CAST(ROUND(AVG(cost)) AS INTEGER) FROM imeis"
                " WHERE product_id=products.id AND status='in_stock')"
                " WHERE track_imei=1 AND stock>0 AND EXISTS(SELECT 1 FROM imeis"
                " WHERE product_id=products.id AND status='in_stock')")


@contextmanager
def transaction(con):
    """Everything inside is saved together, or not at all."""
    con.execute("BEGIN IMMEDIATE")
    try:
        yield con
    except BaseException:
        con.execute("ROLLBACK")
        raise
    else:
        con.execute("COMMIT")


def backup_to(con, target: Path):
    target = Path(target)
    partial = target.with_name(target.name + ".part")
    partial.unlink(missing_ok=True)
    dest = sqlite3.connect(partial)
    try:
        con.backup(dest)
    finally:
        dest.close()
    os.replace(partial, target)


def timestamped_backup(con, folder: Path, prefix="pos-backup") -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{prefix}-{datetime.now():%Y%m%d-%H%M%S}.db"
    backup_to(con, target)
    return target


def daily_backup(con, folder: Path):
    """One file per day, rewritten on each call; old days are pruned."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    backup_to(con, folder / f"daily-{datetime.now():%Y-%m-%d}.db")
    for old in sorted(folder.glob("daily-*.db"))[:-KEEP_BACKUPS]:
        old.unlink()


def restore_from(con, source: Path):
    """Replace all data with a backup file, after checking it really is one."""
    source = Path(source).resolve()
    if not source.is_file():
        raise ValueError(f"This file is not a valid {APP_NAME} backup.")
    live = con.execute("PRAGMA database_list").fetchone()[2]
    if live and source.samefile(live):  # copying a database onto itself never finishes
        raise ValueError("This is the data already in use, not a backup.")
    src = sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True)
    try:
        ok = src.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        names = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not ok or not TABLES <= names:
            raise ValueError(f"This file is not a valid {APP_NAME} backup.")
        src.backup(con)
        prepare(con)
    except sqlite3.DatabaseError as exc:
        raise ValueError(f"This file is not a valid {APP_NAME} backup.") from exc
    finally:
        src.close()
