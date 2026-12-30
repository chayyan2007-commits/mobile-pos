"""Business rules. No UI code here. All money is integer paisa."""
import hashlib
import hmac
import os
import sqlite3
import time
from datetime import date, datetime, timedelta

from .db import transaction


class POSError(Exception):
    """A message that can be shown to the user as it is."""


def fmt(paisa: int) -> str:
    sign = "-" if paisa < 0 else ""
    rupees, rest = divmod(abs(paisa), 100)
    return f"{sign}Rs {rupees:,}" + (f".{rest:02d}" if rest else "")


# strftime month names follow the system language; the app is in English.
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def day_label(day: date) -> str:
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def time_label(stamp: str) -> str:
    """From "2026-12-23 14:05:00" to "23 Dec 2026, 2:05 pm". Runs for every bill in a list, so it
    cuts the text itself: strptime is many times slower."""
    hour = int(stamp[11:13])
    return (f"{int(stamp[8:10])} {MONTHS[int(stamp[5:7]) - 1]} {stamp[:4]},"
            f" {hour % 12 or 12}:{stamp[14:16]} {'pm' if hour > 11 else 'am'}")


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---------- users ----------
def _hash(pin: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, 200_000)


def _check_pin(pin):
    if not (pin.isascii() and pin.isdigit() and 4 <= len(pin) <= 8):
        raise POSError("PIN must be 4 to 8 digits.")


def add_user(con, name, pin, role):
    name = name.strip()
    if not name:
        raise POSError("Enter a user name.")
    _check_pin(pin)
    salt = os.urandom(16)
    try:
        con.execute("INSERT INTO users(name, role, pin_hash, salt) VALUES(?,?,?,?)",
                    (name, role, _hash(pin, salt), salt))
    except sqlite3.IntegrityError:
        raise POSError("A user with this name already exists.")


def set_pin(con, user_id, pin):
    _check_pin(pin)
    salt = os.urandom(16)
    con.execute("UPDATE users SET pin_hash=?, salt=? WHERE id=?", (_hash(pin, salt), salt, user_id))


def set_user_active(con, user_id, active):
    user = con.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not active and user["role"] == "owner":
        others = con.execute("SELECT COUNT(*) FROM users WHERE role='owner' AND active=1 AND id<>?",
                             (user_id,)).fetchone()[0]
        if not others:
            raise POSError("The only owner cannot be disabled.")
    con.execute("UPDATE users SET active=? WHERE id=?", (int(active), user_id))


LOCK_SECONDS, LOCK_AFTER = 30, 5


def login(con, user_id, pin):
    """The user, or None for a wrong PIN. Wrong tries are counted in the database, so closing
    and reopening the app does not give more guesses."""
    key = f"wrong_pins_{user_id}"
    count, _, until = get_setting(con, key, "0 0").partition(" ")
    wait = float(until) - time.time()
    if 0 < wait <= LOCK_SECONDS:  # longer means the PC clock was changed: do not lock forever
        raise POSError(f"Too many wrong tries. Wait {int(wait) + 1} seconds.")
    user = con.execute("SELECT * FROM users WHERE id=? AND active=1", (user_id,)).fetchone()
    if user and hmac.compare_digest(user["pin_hash"], _hash(pin, user["salt"])):
        set_setting(con, key, "0 0")
        return user
    count = int(count) + 1
    locked = count % LOCK_AFTER == 0
    set_setting(con, key, f"{count} {time.time() + LOCK_SECONDS if locked else 0}")
    return None


def clock_is_behind(con):
    """True if a bill is dated in the future: the PC clock is wrong and reports would be too."""
    latest = con.execute("SELECT MAX(created_at) FROM sales").fetchone()[0]
    return bool(latest and latest > now())


# ---------- settings ----------
def get_setting(con, key, default=""):
    row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def set_setting(con, key, value):
    con.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value))


# ---------- products and stock ----------
def get_product(con, product_id):
    row = con.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
    if row is None:
        raise POSError("Product not found.")
    return row


def list_products(con, search="", category="", low_only=False):
    sql = ["SELECT * FROM products WHERE active=1"]
    args = []
    for word in search.split():
        sql.append("AND (name || ' ' || brand || ' ' || category) LIKE ? ESCAPE '!'")
        word = word.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        args.append(f"%{word}%")
    if category:
        sql.append("AND category=?")
        args.append(category)
    if low_only:
        sql.append("AND stock <= low_stock")
    sql.append("ORDER BY name COLLATE NOCASE")
    return con.execute(" ".join(sql), args).fetchall()


def categories(con):
    return [r[0] for r in con.execute(
        "SELECT DISTINCT category FROM products WHERE active=1 AND category<>'' ORDER BY 1")]


def save_product(con, product_id, *, name, brand, category, cost_price, sale_price,
                 low_stock, track_imei):
    if not name.strip():
        raise POSError("Enter a product name.")
    if sale_price <= 0:
        raise POSError("Enter a sale price.")
    values = (name.strip(), brand.strip(), category.strip(), cost_price, sale_price,
              low_stock, int(track_imei))
    with transaction(con):
        if con.execute("SELECT 1 FROM products WHERE active=1 AND name=? COLLATE NOCASE"
                       " AND brand=? COLLATE NOCASE AND id IS NOT ?",
                       (name.strip(), brand.strip(), product_id)).fetchone():
            raise POSError("A product with this name and brand already exists.")
        if product_id is None:
            return con.execute(
                "INSERT INTO products(name, brand, category, cost_price, sale_price, low_stock,"
                " track_imei) VALUES(?,?,?,?,?,?,?)", values).lastrowid
        old = get_product(con, product_id)
        if old["track_imei"] != int(track_imei):
            used = con.execute("SELECT EXISTS(SELECT 1 FROM stock_moves WHERE product_id=?)",
                               (product_id,)).fetchone()[0]
            if used:
                raise POSError("IMEI tracking cannot be changed after stock has been added.")
        con.execute(
            "UPDATE products SET name=?, brand=?, category=?, cost_price=?, sale_price=?,"
            " low_stock=?, track_imei=? WHERE id=?", values + (product_id,))
        return product_id


def delete_product(con, product_id):
    """Hidden, not erased: old bills still refer to it."""
    with transaction(con):
        if get_product(con, product_id)["stock"]:
            raise POSError("This product still has stock. Remove the stock first.")
        con.execute("UPDATE products SET active=0 WHERE id=?", (product_id,))


def _receive(con, product, qty, unit_cost):
    """Add units and keep cost_price as the weighted average."""
    total = product["stock"] + qty
    cost = round((product["stock"] * product["cost_price"] + qty * unit_cost) / total)
    con.execute("UPDATE products SET stock=?, cost_price=? WHERE id=?", (total, cost, product["id"]))
    _sync_phone_cost(con, product)


def _sync_phone_cost(con, product):
    """Phones have their own cost each; the product shows the average of those still in stock."""
    if product["track_imei"]:
        average = con.execute("SELECT AVG(cost) FROM imeis WHERE product_id=? AND status='in_stock'",
                              (product["id"],)).fetchone()[0]
        if average is not None:
            con.execute("UPDATE products SET cost_price=? WHERE id=?", (round(average), product["id"]))


def stock_value(con):
    """What the stock in the shop cost."""
    return con.execute(
        "SELECT COALESCE(SUM(CASE WHEN track_imei THEN (SELECT COALESCE(SUM(cost), 0) FROM imeis"
        " WHERE product_id=products.id AND status='in_stock') ELSE stock*cost_price END), 0)"
        " FROM products WHERE active=1").fetchone()[0]


def _move(con, product_id, qty, unit_cost, note, user_id, loss=False):
    con.execute("INSERT INTO stock_moves(product_id, qty, unit_cost, note, created_at, user_id,"
                " loss) VALUES(?,?,?,?,?,?,?)",
                (product_id, qty, unit_cost, note, now(), user_id, int(loss)))


def add_stock(con, product_id, qty, unit_cost, user_id=None, imeis=()):
    if unit_cost <= 0:
        raise POSError("Enter the cost per unit. Without it the profit would be wrong.")
    with transaction(con):
        product = get_product(con, product_id)
        if product["track_imei"]:
            imeis = [i.strip() for i in imeis if i.strip()]
            if not imeis:
                raise POSError("Enter at least one IMEI.")
            qty = len(imeis)
            for imei in imeis:
                if not (imei.isascii() and imei.isdigit() and len(imei) == 15):
                    raise POSError(f"{imei} is not an IMEI. An IMEI has 15 digits (dial *#06#).")
                row = con.execute("SELECT * FROM imeis WHERE imei=?", (imei,)).fetchone()
                if row is None:
                    con.execute("INSERT INTO imeis(product_id, imei, cost) VALUES(?,?,?)",
                                (product_id, imei, unit_cost))
                elif row["status"] == "in_stock":
                    raise POSError(f"IMEI {imei} is already in stock.")
                else:  # the shop bought this phone back
                    con.execute("UPDATE imeis SET product_id=?, cost=?, status='in_stock'"
                                " WHERE id=?", (product_id, unit_cost, row["id"]))
        if qty <= 0:
            raise POSError("Quantity must be at least 1.")
        _receive(con, product, qty, unit_cost)
        _move(con, product_id, qty, unit_cost, "purchase", user_id)


def remove_stock(con, product_id, qty, note, user_id=None, imei_id=None, loss=True):
    """Damaged or lost stock (loss=True, lowers net profit) or a wrong entry (loss=False)."""
    with transaction(con):
        product = get_product(con, product_id)
        cost = product["cost_price"]
        if product["track_imei"]:
            row = con.execute("SELECT * FROM imeis WHERE id=? AND product_id=? AND status='in_stock'",
                              (imei_id, product_id)).fetchone()
            if row is None:
                raise POSError("Select an IMEI that is in stock.")
            con.execute("UPDATE imeis SET status='removed' WHERE id=?", (imei_id,))
            qty, cost = 1, row["cost"]
        if not 0 < qty <= product["stock"]:
            raise POSError("Quantity is more than the stock.")
        con.execute("UPDATE products SET stock=stock-? WHERE id=?", (qty, product_id))
        _sync_phone_cost(con, product)
        _move(con, product_id, -qty, cost, note or "removed", user_id, loss)


def available_imeis(con, product_id):
    return con.execute("SELECT * FROM imeis WHERE product_id=? AND status='in_stock' ORDER BY imei",
                       (product_id,)).fetchall()


# ---------- sales ----------
def bill_cost(con, lines):
    """What the shop paid for the items on this bill."""
    total = 0
    for line in lines:
        cost = get_product(con, line["product_id"])["cost_price"]
        if line.get("imei_id"):
            cost = con.execute("SELECT cost FROM imeis WHERE id=?", (line["imei_id"],)).fetchone()[0]
        total += line["qty"] * cost
    return total


def complete_sale(con, lines, discount=0, user_id=None, when=None):
    """lines: dicts with product_id, qty, unit_price and imei_id (phones only)."""
    if not lines:
        raise POSError("The cart is empty.")
    with transaction(con):
        subtotal = sum(line["qty"] * line["unit_price"] for line in lines)
        if not 0 <= discount <= subtotal:
            raise POSError("Discount cannot be more than the bill.")
        seller = con.execute("SELECT role FROM users WHERE id=?", (user_id,)).fetchone()
        if seller and seller["role"] != "owner" and subtotal - discount < bill_cost(con, lines):
            raise POSError("This price is too low. Only the owner can sell at this price.")
        sale_id = con.execute(
            "INSERT INTO sales(created_at, user_id, discount, total) VALUES(?,?,?,?)",
            (when or now(), user_id, discount, subtotal - discount)).lastrowid
        remaining, unshared = discount, subtotal
        for line in lines:
            product = get_product(con, line["product_id"])
            qty, price, imei_id = line["qty"], line["unit_price"], line.get("imei_id")
            if qty <= 0 or price < 0:
                raise POSError("Invalid quantity or price.")
            if qty > product["stock"]:
                raise POSError(f"Not enough stock: {product['name']} (only {product['stock']} left).")
            name, cost = product["name"], product["cost_price"]
            if product["track_imei"]:
                row = con.execute(
                    "SELECT * FROM imeis WHERE id=? AND product_id=? AND status='in_stock'",
                    (imei_id, product["id"])).fetchone()
                if row is None or qty != 1:
                    raise POSError(f"Select an available IMEI for {name}.")
                con.execute("UPDATE imeis SET status='sold' WHERE id=?", (imei_id,))
                cost = row["cost"]
            else:
                imei_id = None
            # Split the bill discount over the lines so product profits add up exactly.
            amount = qty * price
            share = remaining * amount // unshared // 100 * 100 if unshared else 0
            if unshared == amount:  # last line takes what is left
                share = remaining
            remaining, unshared = remaining - share, unshared - amount
            con.execute(
                "INSERT INTO sale_items(sale_id, product_id, name, qty, unit_price, unit_cost,"
                " discount, imei_id) VALUES(?,?,?,?,?,?,?,?)",
                (sale_id, product["id"], name, qty, price, cost, share, imei_id))
            con.execute("UPDATE products SET stock=stock-? WHERE id=?", (qty, product["id"]))
            _sync_phone_cost(con, product)
    return sale_id


def cancel_sale(con, sale_id, reason=""):
    """Cancel a whole bill: stock and IMEIs come back, reports drop it."""
    with transaction(con):
        sale = con.execute("SELECT * FROM sales WHERE id=?", (sale_id,)).fetchone()
        if sale is None or sale["cancelled_at"]:
            raise POSError("This bill is already cancelled or does not exist.")
        for item in con.execute("SELECT * FROM sale_items WHERE sale_id=?", (sale_id,)).fetchall():
            if item["imei_id"]:
                if con.execute("SELECT 1 FROM sale_items WHERE imei_id=? AND id>?",
                               (item["imei_id"], item["id"])).fetchone():
                    raise POSError("A phone on this bill was sold again later, so this old bill"
                                   " cannot be cancelled.")
                changed = con.execute("UPDATE imeis SET status='in_stock' WHERE id=?"
                                      " AND status='sold'", (item["imei_id"],)).rowcount
                if not changed:
                    raise POSError("A phone on this bill was bought back into stock, so the bill"
                                   " cannot be cancelled.")
            product = get_product(con, item["product_id"])
            _receive(con, product, item["qty"], item["unit_cost"])
            con.execute("UPDATE products SET active=1 WHERE id=?", (product["id"],))
        con.execute("UPDATE sales SET cancelled_at=?, cancel_reason=? WHERE id=?",
                    (now(), reason.strip(), sale_id))


def _stamps(start, end):
    """First and last second of the period. Plain text limits let SQLite use its index."""
    return f"{start.isoformat()} 00:00:00", f"{end.isoformat()} 23:59:59"


def list_sales(con, start: date, end: date):
    return con.execute(
        "SELECT s.*, u.name AS user_name,"
        " (SELECT group_concat(name || ' × ' || qty, ', ') FROM sale_items WHERE sale_id=s.id) AS items"
        " FROM sales s LEFT JOIN users u ON u.id=s.user_id"
        " WHERE s.created_at BETWEEN ? AND ? ORDER BY s.id DESC", _stamps(start, end)).fetchall()


def sale_items(con, sale_id):
    return con.execute(
        "SELECT i.*, m.imei FROM sale_items i LEFT JOIN imeis m ON m.id=i.imei_id"
        " WHERE i.sale_id=? ORDER BY i.id", (sale_id,)).fetchall()


# ---------- expenses ----------
def add_expense(con, day: date, description, amount):
    if not description.strip() or amount <= 0:
        raise POSError("Enter a description and an amount.")
    if day > date.today():
        raise POSError("The date is in the future.")
    con.execute("INSERT INTO expenses(day, description, amount) VALUES(?,?,?)",
                (day.isoformat(), description.strip(), amount))


def delete_expense(con, expense_id):
    con.execute("DELETE FROM expenses WHERE id=?", (expense_id,))


def list_expenses(con, start, end):
    return con.execute("SELECT * FROM expenses WHERE day BETWEEN ? AND ? ORDER BY day DESC, id DESC",
                       (start.isoformat(), end.isoformat())).fetchall()


# ---------- reports ----------
PERIODS = ["Today", "Yesterday", "This week", "Last week", "This month", "Last month",
           "This year", "Custom"]


def period(name, today=None):
    """Weeks start on Monday."""
    today = today or date.today()
    monday = today - timedelta(days=today.weekday())
    first = today.replace(day=1)
    if name == "Yesterday":
        day = today - timedelta(days=1)
        return day, day
    if name == "This week":
        return monday, today
    if name == "Last week":
        return monday - timedelta(days=7), monday - timedelta(days=1)
    if name == "This month":
        return first, today
    if name == "Last month":
        end = first - timedelta(days=1)
        return end.replace(day=1), end
    if name == "This year":
        return today.replace(month=1, day=1), today
    return today, today


def _same_day(day, year, month):
    """That day in another month, or its last day if the month is shorter."""
    last = (date(year, month, 28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return min(date(year, month, 1) + timedelta(days=day - 1), last)


def previous_period(name, start, end):
    """The fair period to compare with: 1-23 Dec against 1-23 Nov, a full month against a full month."""
    if name in ("This month", "Last month"):
        before = start - timedelta(days=1)
        first = before.replace(day=1)
        return first, before if name == "Last month" else _same_day(end.day, before.year, before.month)
    if name == "This year":
        return start.replace(year=start.year - 1), _same_day(end.day, end.year - 1, end.month)
    if name in ("This week", "Last week"):
        return start - timedelta(days=7), end - timedelta(days=7)
    last = start - timedelta(days=1)
    return last - (end - start), last


_SOLD = (" FROM sale_items i JOIN sales s ON s.id=i.sale_id"
         " WHERE s.cancelled_at IS NULL AND s.created_at BETWEEN ? AND ?")
_REVENUE = "COALESCE(SUM(i.qty*i.unit_price - i.discount), 0)"
_PROFIT = "COALESCE(SUM(i.qty*(i.unit_price - i.unit_cost) - i.discount), 0)"


def summary(con, start, end):
    args = _stamps(start, end)
    row = dict(con.execute(
        f"SELECT COUNT(DISTINCT s.id) AS bills, COALESCE(SUM(i.qty), 0) AS units,"
        f" {_REVENUE} AS revenue, {_PROFIT} AS profit" + _SOLD, args).fetchone())
    row["expenses"] = con.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE day BETWEEN ? AND ?",
        (start.isoformat(), end.isoformat())).fetchone()[0]
    row["losses"] = con.execute(
        "SELECT COALESCE(SUM(-qty*unit_cost), 0) FROM stock_moves WHERE loss=1"
        " AND created_at BETWEEN ? AND ?", args).fetchone()[0]
    row["net"] = row["profit"] - row["expenses"] - row["losses"]
    return row


def top_products(con, start, end, limit=50):
    return con.execute(
        f"SELECT p.id, p.name, p.brand, p.category, SUM(i.qty) AS units, {_REVENUE} AS revenue, {_PROFIT} AS profit"
        + _SOLD.replace(" WHERE", " JOIN products p ON p.id=i.product_id WHERE")
        + " GROUP BY p.id ORDER BY units DESC, revenue DESC LIMIT ?",
        (*_stamps(start, end), limit)).fetchall()


def trend(con, start, end):
    """(label, revenue) per day, or per month for long ranges. Empty days show as zero."""
    monthly = (end - start).days > 62
    key = "substr(s.created_at, 1, 7)" if monthly else "substr(s.created_at, 1, 10)"
    found = dict(con.execute(f"SELECT {key}, {_REVENUE}" + _SOLD + " GROUP BY 1",
                             _stamps(start, end)).fetchall())
    result, day = [], start
    while day <= end:
        k = day.strftime("%Y-%m") if monthly else day.isoformat()
        month = MONTHS[day.month - 1]
        label = f"{month} {day.year}" if monthly else f"{day.day} {month}"
        result.append((label, found.get(k, 0)))
        day = ((day.replace(day=1) + timedelta(days=32)).replace(day=1) if monthly
               else day + timedelta(days=1))
    return result
