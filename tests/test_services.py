from datetime import date

import pytest

from pos import db, services as s

TODAY = date.today()
A, B = "356000000000001", "356000000000002"


@pytest.fixture
def con(tmp_path):
    connection = db.connect(tmp_path / "pos.db")
    yield connection
    connection.close()


def product(con, name="Charger", cost=10000, price=15000, imei=False):
    return s.save_product(con, None, name=name, brand="", category="Acc", cost_price=cost,
                          sale_price=price, low_stock=2, track_imei=imei)


def line(pid, qty=1, price=15000, imei_id=None):
    return {"product_id": pid, "qty": qty, "unit_price": price, "imei_id": imei_id}


def test_sale_reduces_stock_and_reports_profit(con):
    pid = product(con)
    s.add_stock(con, pid, 10, 10000)
    s.complete_sale(con, [line(pid, 3)], discount=1000)
    assert s.get_product(con, pid)["stock"] == 7
    result = s.summary(con, TODAY, TODAY)
    assert (result["units"], result["revenue"], result["profit"]) == (3, 44000, 14000)


def test_discount_split_stays_whole_rupees_and_adds_up(con):
    ids = [product(con, n) for n in "ABC"]
    for pid in ids:
        s.add_stock(con, pid, 1, 10000)
    sale = s.complete_sale(con, [line(pid) for pid in ids], discount=10000)
    shares = [i["discount"] for i in s.sale_items(con, sale)]
    assert sum(shares) == 10000 and not any(x % 100 for x in shares)


def test_overselling_saves_nothing(con):
    a, b = product(con, "A"), product(con, "B")
    s.add_stock(con, a, 5, 10000)
    s.add_stock(con, b, 1, 10000)
    with pytest.raises(s.POSError):
        s.complete_sale(con, [line(a, 2), line(b, 2)])
    with pytest.raises(s.POSError):
        s.complete_sale(con, [line(b), line(b)])
    assert (s.get_product(con, a)["stock"], s.get_product(con, b)["stock"]) == (5, 1)
    assert s.list_sales(con, TODAY, TODAY) == []


def test_old_profit_survives_price_change(con):
    pid = product(con)
    s.add_stock(con, pid, 2, 10000)
    s.complete_sale(con, [line(pid)])
    s.add_stock(con, pid, 1, 20000)
    assert s.get_product(con, pid)["cost_price"] == 15000
    assert s.summary(con, TODAY, TODAY)["profit"] == 5000


def test_cancel_restores_stock_and_imei(con):
    pid = product(con, "Phone", imei=True)
    s.add_stock(con, pid, 0, 10000, imeis=[A, B])
    imei = s.available_imeis(con, pid)[0]["id"]
    sale = s.complete_sale(con, [line(pid, imei_id=imei)])
    with pytest.raises(s.POSError):
        s.complete_sale(con, [line(pid, imei_id=imei)])
    s.cancel_sale(con, sale, "wrong")
    assert s.get_product(con, pid)["stock"] == 2
    assert len(s.available_imeis(con, pid)) == 2
    assert s.summary(con, TODAY, TODAY)["revenue"] == 0
    with pytest.raises(s.POSError):
        s.cancel_sale(con, sale)


def test_duplicate_imei_rejected(con):
    pid = product(con, "Phone", imei=True)
    with pytest.raises(s.POSError):
        s.add_stock(con, pid, 0, 10000, imeis=[A, A])
    assert s.get_product(con, pid)["stock"] == 0


def test_date_ranges_and_expenses(con):
    pid = product(con)
    s.add_stock(con, pid, 10, 10000)
    s.complete_sale(con, [line(pid)], when="2026-11-15 10:00:00")
    s.complete_sale(con, [line(pid, 2)], when="2026-12-23 10:00:00")
    today = date(2026, 12, 23)
    s.add_expense(con, today, "Bijli", 3000)
    last = s.summary(con, *s.period("Last month", today))
    this = s.summary(con, *s.period("This month", today))
    assert (last["units"], this["units"], this["net"]) == (1, 2, 7000)
    assert s.top_products(con, *s.period("This year", today))[0]["units"] == 3
    assert len(s.trend(con, *s.period("Last month", today))) == 30
    assert len(s.trend(con, date(2026, 1, 1), today)) == 12


def test_login_and_last_owner(con):
    s.add_user(con, "Ali", "1234", "owner")
    uid = con.execute("SELECT id FROM users").fetchone()[0]
    assert s.login(con, uid, "1234") and not s.login(con, uid, "0000")
    with pytest.raises(s.POSError):
        s.set_user_active(con, uid, False)


def test_backup_and_restore(con, tmp_path):
    pid = product(con)
    backup = db.timestamped_backup(con, tmp_path / "b")
    s.add_stock(con, pid, 4, 10000)
    db.restore_from(con, backup)
    assert s.get_product(con, pid)["stock"] == 0
    junk = tmp_path / "junk.db"
    junk.write_text("not a database")
    with pytest.raises(ValueError):
        db.restore_from(con, junk)


# ---------- bugs found by trying to break the app ----------
def phone(con, *costs):
    pid = product(con, "Phone", imei=True)
    for imei, cost in zip((A, B), costs):
        s.add_stock(con, pid, 0, cost, imeis=[imei])
    return pid, {i["imei"]: i["id"] for i in s.available_imeis(con, pid)}


def test_old_bill_of_resold_phone_cannot_be_cancelled(con):
    pid, ids = phone(con, 10000)
    first = s.complete_sale(con, [line(pid, imei_id=ids[A])])
    s.add_stock(con, pid, 0, 9000, imeis=[A])
    second = s.complete_sale(con, [line(pid, imei_id=ids[A])])
    with pytest.raises(s.POSError):
        s.cancel_sale(con, first)
    assert s.get_product(con, pid)["stock"] == 0
    s.cancel_sale(con, second)
    assert s.get_product(con, pid)["stock"] == 1


def test_phone_stock_value_uses_the_phones_left(con):
    pid, ids = phone(con, 10000, 30000)
    assert s.stock_value(con) == 40000
    s.complete_sale(con, [line(pid, price=50000, imei_id=ids[B])])
    assert s.stock_value(con) == s.get_product(con, pid)["cost_price"] == 10000


def test_damage_lowers_net_profit_but_wrong_entry_does_not(con):
    pid = product(con)
    s.add_stock(con, pid, 5, 10000)
    s.remove_stock(con, pid, 1, "typo", loss=False)
    assert s.summary(con, TODAY, TODAY)["net"] == 0
    s.remove_stock(con, pid, 2, "broken")
    data = s.summary(con, TODAY, TODAY)
    assert (data["losses"], data["profit"], data["net"]) == (20000, 0, -20000)


def test_salesman_cannot_sell_below_cost_but_owner_can(con):
    s.add_user(con, "Owner", "1234", "owner")
    s.add_user(con, "Ali", "1234", "salesman")
    pid = product(con)
    s.add_stock(con, pid, 5, 10000)
    for bad in (dict(lines=[line(pid, price=100)]), dict(lines=[line(pid)], discount=6000)):
        with pytest.raises(s.POSError):
            s.complete_sale(con, **bad, user_id=2)
    s.complete_sale(con, [line(pid)], discount=5000, user_id=2)
    s.complete_sale(con, [line(pid, price=100)], user_id=1)


@pytest.mark.parametrize("change", [dict(price=0), dict(name="  "), dict(name="charger")])
def test_bad_products_rejected(con, change):
    product(con)
    with pytest.raises(s.POSError):
        product(con, **{"name": "Other", **change})


def test_bad_stock_and_expense_rejected(con):
    pid, _ = phone(con)
    for imei in ("abc", "123", "35600000000000x"):
        with pytest.raises(s.POSError):
            s.add_stock(con, pid, 0, 10000, imeis=[imei])
    with pytest.raises(s.POSError):
        s.add_stock(con, product(con), 5, 0)
    with pytest.raises(s.POSError):
        s.add_expense(con, date(2999, 1, 1), "Rent", 100)


def test_search_treats_symbols_as_text(con):
    product(con, "Cover 50% off")
    product(con, "Cable")
    assert len(s.list_products(con, "%")) == 1
    assert s.list_products(con, "_") == []


def test_lockout_survives_restart_and_expires(con, monkeypatch):
    s.add_user(con, "Ali", "1234", "owner")
    for _ in range(5):
        assert s.login(con, 1, "0000") is None
    with pytest.raises(s.POSError):
        s.login(con, 1, "1234")
    later = s.time.time() + 31
    monkeypatch.setattr(s.time, "time", lambda: later)
    assert s.login(con, 1, "1234")


def test_restore_refuses_live_file(con, tmp_path):
    with pytest.raises(ValueError):
        db.restore_from(con, tmp_path / "pos.db")
    with pytest.raises(ValueError):
        db.restore_from(con, tmp_path)


def test_database_from_first_version_is_upgraded(tmp_path):
    old = db.sqlite3.connect(tmp_path / "old.db")
    old.executescript(db.SCHEMA)
    assert "loss" not in {r[1] for r in old.execute("PRAGMA table_info(stock_moves)")}
    old.close()
    con = db.connect(tmp_path / "old.db")
    assert s.summary(con, TODAY, TODAY)["losses"] == 0
    con.close()


@pytest.mark.parametrize("name, today, expected", [
    ("This month", date(2026, 12, 23), (date(2026, 11, 1), date(2026, 11, 23))),
    ("This month", date(2026, 3, 31), (date(2026, 2, 1), date(2026, 2, 28))),
    ("Last month", date(2026, 1, 9), (date(2025, 11, 1), date(2025, 11, 30))),
    ("This year", date(2028, 2, 29), (date(2027, 1, 1), date(2027, 2, 28))),
    ("This week", date(2026, 12, 23), (date(2026, 12, 14), date(2026, 12, 16))),
    ("Today", date(2026, 3, 1), (date(2026, 2, 28), date(2026, 2, 28)))])
def test_fair_comparison_period(name, today, expected):
    assert s.previous_period(name, *s.period(name, today)) == expected


def test_random_shop_day_always_adds_up(con):
    """Many random actions; stock, bills and profit must match a separate simple count."""
    import random
    rng = random.Random(7)
    ids = [product(con, f"P{i}") for i in range(4)]
    stock = dict.fromkeys(ids, 0)
    bills = {}
    for _ in range(400):
        action, pid = rng.random(), rng.choice(ids)
        if action < 0.35:
            qty = rng.randint(1, 9)
            s.add_stock(con, pid, qty, rng.randint(50, 200) * 100)
            stock[pid] += qty
        elif action < 0.85:
            lines = [line(p, rng.randint(1, stock[p]), rng.randint(1, 400) * 100)
                     for p in rng.sample(ids, 3) if stock[p]]
            if not lines:
                continue
            gross = sum(x["qty"] * x["unit_price"] for x in lines)
            discount = rng.randint(0, gross // 100) * 100
            bills[s.complete_sale(con, lines, discount)] = (lines, gross - discount)
            for x in lines:
                stock[x["product_id"]] -= x["qty"]
        elif bills:
            sale = rng.choice(list(bills))
            for x in bills.pop(sale)[0]:
                stock[x["product_id"]] += x["qty"]
            s.cancel_sale(con, sale)
    assert {p: s.get_product(con, p)["stock"] for p in ids} == stock
    data, top = s.summary(con, TODAY, TODAY), s.top_products(con, TODAY, TODAY)
    assert data["revenue"] == sum(total for _, total in bills.values()) == sum(t["revenue"] for t in top)
    assert data["bills"] == len(bills) and data["profit"] == sum(t["profit"] for t in top)
    items = [i for b in bills for i in s.sale_items(con, b)]
    assert all(0 <= i["discount"] <= i["qty"] * i["unit_price"] for i in items)


@pytest.mark.parametrize("stamp, shown", [
    ("2026-12-03 00:05:09", "3 Dec 2026, 12:05 am"), ("2026-01-23 12:00:00", "23 Jan 2026, 12:00 pm"),
    ("2026-06-30 23:59:59", "30 Jun 2026, 11:59 pm")])
def test_time_label(stamp, shown):
    assert s.time_label(stamp) == shown


def test_first_and_last_second_of_a_day_are_counted(con):
    pid = product(con)
    s.add_stock(con, pid, 9, 10000)
    for when in ("2026-12-22 23:59:59", "2026-12-23 00:00:00", "2026-12-23 23:59:59", "2026-12-24 00:00:00"):
        s.complete_sale(con, [line(pid)], when=when)
    day = date(2026, 12, 23)
    assert s.summary(con, day, day)["bills"] == len(s.list_sales(con, day, day)) == 2
    assert s.trend(con, day, day) == [("23 Dec", 30000)]
