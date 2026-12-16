from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from sqlalchemy import text


def together(*commands):
    barrier = Barrier(len(commands))

    def run(fn):
        barrier.wait(timeout=10)
        return fn()

    with ThreadPoolExecutor(max_workers=len(commands)) as pool:
        return [f.result(timeout=25) for f in [pool.submit(run, fn) for fn in commands]]


def test_manager_deal_permissions_and_retry(shift):
    body = {
        "name": "Lunch tray",
        "price": 89000,
        "description": "Burger, fries and cola.",
    }
    assert shift.client("foh").request("/admin/deals", body).status_code == 403
    key = str(uuid4())
    deal = shift.m.post("/admin/deals", body, key)
    assert shift.m.post("/admin/deals", body, key)["id"] == deal["id"]
    [published] = [i for i in shift.g.get("/menu")["items"] if i["id"] == deal["id"]]
    [included] = published["options"]
    assert included["delta"] == 0 and included["name"] == body["description"]


def test_a01_pickup(shift):
    s = shift
    o = s.order()
    oid = o["id"]
    assert o["ticket"]["status"] == "queued" and len(o["rounds"]) == 1
    s.cook(oid)
    assert s.g.get("/orders/" + oid)["summary"] == "Ready"
    assert s.current(oid)["billing_state"] == "unpaid"
    r = s.client("cashier").post("/orders/" + oid + "/settle", s.tender(oid))
    assert (
        r["snapshot"]["summary"] == "Collected"
        and r["snapshot"]["billing_state"] == "paid"
    )


def test_a02_a03_preorders_compete(shift):
    s = shift
    t = s.table()
    first = s.order("dine_in")
    second = s.order("dine_in")
    other = s.client("foh")
    assert first["ticket"] is None and first["stage"] == "waiting"

    def seat(actor, o):
        return actor.request(
            "/staff/tables/" + t["id"] + "/seat",
            {
                "order_id": o["id"],
                "version": o["version"],
                "arrival_code": o["arrival_code"],
            },
        )

    responses = together(lambda: seat(s.m, first), lambda: seat(other, second))
    assert sorted(r.status_code for r in responses) == [201, 409]
    states = [s.current(o["id"]) for o in (first, second)]
    assert sorted(o["stage"] for o in states) == ["open", "waiting"]
    assert sum(bool(o["rounds"][0]["ticket_id"]) for o in states) == 1


def test_a04_a05_a15_worked_shift_and_turnover(shift):
    s = shift
    t = s.table()
    assert s.g.get("/table-links/" + t["locator"]) == {"label": t["label"]}
    assert (
        s.g.request(
            "/visits/join", {"locator": t["locator"], "code": "wrong"}
        ).status_code
        == 403
    )
    _, seat = s.seat(t)
    oid = seat["order"]["id"]
    waiter = s.client("foh")
    burger = s.add(s.g, oid, qty=2)
    pickup = s.client()
    pickup_order = pickup.post(
        "/orders", {"name": "Pickup", "contact": "000000", "quote": s.quote(pickup)}
    )
    fries = s.add(waiter, oid, "Parmesan Fries")
    water = s.add(s.g, oid, "Still Water", 2)
    assert [
        r["ticket"]["queue_number"] for r in (burger, pickup_order, fries, water)
    ] == sorted(
        r["ticket"]["queue_number"] for r in (burger, pickup_order, fries, water)
    )
    assert water["bill"]["total_minor"] == 171000 and len(water["rounds"]) == 3
    assert [r["lines"][0]["name"] for r in water["rounds"]] == [
        "Crispy Chicken",
        "Parmesan Fries",
        "Still Water",
    ]
    assert len(s.m.get("/staff/orders?search=" + water["order_number"])) == 1
    s.cook(oid, True)
    r = s.m.post("/orders/" + oid + "/settle", s.tender(oid, 200000))
    assert r["snapshot"]["payment"]["change"] == 29000
    next_party = s.m.post("/staff/tables/" + t["id"] + "/seat", {})
    assert next_party["order"]["bill"]["total_minor"] == 0
    assert s.g.client.get("/api/orders/" + next_party["order"]["id"]).status_code in (
        401,
        404,
    )
    assert (
        s.client()
        .request("/visits/join", {"locator": t["locator"], "code": seat["code"]})
        .status_code
        == 403
    )


def test_a06_a07_concurrent_rounds_and_replay(shift):
    s = shift
    _, seat = s.seat()
    oid = seat["order"]["id"]
    path = "/orders/" + oid + "/rounds"
    waiter = s.client("foh")
    first = s.add(s.g, oid)
    s.m.post(
        "/kitchen/tickets/" + first["rounds"][0]["ticket_id"] + "/transition",
        {"state": "preparing"},
    )
    body = {"quote": s.quote(s.g, "Still Water", 1, "dine_in", oid)}
    key = str(uuid4())
    staff = {"quote": s.quote(waiter, "Parmesan Fries", 1, "dine_in", oid)}
    results = together(
        lambda: s.g.post(path, body, key), lambda: waiter.post(path, staff)
    )
    assert sorted(r["round_number"] for r in results) == [2, 3]
    assert s.g.post(path, body, key) == results[0]
    assert s.g.request(path, {"quote": "changed"}, key).status_code == 409
    again = s.g.post(path, body)
    assert again["round_number"] == 4 and again["rounds"][0]["state"] == "preparing"
    with s.owner.connect() as c:
        assert c.execute(
            text(
                "select count(distinct round_no),count(distinct t.id) from order_rounds r join kitchen_tickets t on r.id=t.round_id where r.order_id=:o"
            ),
            {"o": oid},
        ).one() == (4, 4)


def test_a08_a09_requote_and_revise(shift):
    s = shift
    o = s.order("dine_in")
    t = s.table()
    item = s.menu["Crispy Chicken"]
    quote = s.quote(s.g)
    url = "/api/admin/menu-items/" + item["id"]

    def edit(fields):
        r = s.m.client.patch(
            url, json=fields, headers={"Idempotency-Key": str(uuid4())}
        )
        assert r.status_code == 200, r.text

    try:
        edit({"price": item["price"] + 50})
        assert (
            s.g.request(
                "/orders", {"name": "Guest", "contact": "00000", "quote": quote}
            ).status_code
            == 409
        )
        edit({"available": False})
        seat = {
            "version": o["version"],
            "arrival_code": o["arrival_code"],
            "order_id": o["id"],
        }
        assert s.m.request("/staff/tables/" + t["id"] + "/seat", seat).json()["detail"][
            "items"
        ] == [item["name"]]
        r = s.m.post(
            "/orders/" + o["id"] + "/revise-preorder",
            {
                "version": o["version"],
                "line_ids": [o["rounds"][0]["lines"][0]["id"]],
                "reason": "Guest chose fries",
                "guest_agreed": True,
                "quote": s.quote(s.m, "Parmesan Fries", 1, "dine_in", o["id"]),
            },
        )
        assert r["rounds"][0]["ticket_id"] is None and r["bill"]["total_minor"] == 25000
        seated = s.m.post(
            "/staff/tables/" + t["id"] + "/seat", {**seat, "version": r["version"]}
        )
        assert len(seated["order"]["rounds"]) == 1
    finally:
        edit({"price": item["price"], "available": True})


def test_a10_a11_a17_permissions_and_notices(shift):
    s = shift
    o = s.order(quantity=3)
    oid = o["id"]
    p = "/orders/" + oid + "/adjustments"
    line = o["rounds"][0]["lines"][0]["id"]
    tid = o["rounds"][0]["ticket_id"]
    waiter = s.client("foh")
    k = s.client("kitchen")

    def cmd(kind, **extra):
        return {
            "kind": kind,
            "reason": "Guest request",
            "line_id": line,
            "version": s.current(oid)["version"],
            **extra,
        }

    waiter.post(p, cmd("void", quantity=1))
    k.post("/kitchen/tickets/" + tid + "/transition", {"state": "preparing"})
    assert waiter.request(p, cmd("void", quantity=1)).status_code == 403
    s.m.post(p, cmd("void", quantity=1))
    ticket = next(x for x in k.get("/kitchen/tickets") if x["id"] == tid)
    assert (
        ticket["lines"][0]["quantity"] == 1
        and len(ticket["notices"]) == 1
        and "contact" not in ticket
    )
    k.post(
        "/kitchen/tickets/" + tid + "/acknowledge",
        {"notice_ids": [ticket["notices"][0]["id"]]},
    )
    assert k.request(p, cmd("discount", amount=2)).status_code == 403
    s.m.post(p, cmd("discount", amount=2))
    assert s.m.request(p, cmd("discount", amount=1000000)).status_code == 422
    updated = s.m.post(p, cmd("charge", line_id=None, amount=500))
    assert len(updated["rounds"]) == 1 and updated["bill"]["total_minor"] == 65498
    assert s.client().client.get("/api/orders/" + oid).status_code == 404
    assert s.client().client.get("/api/orders/" + o["order_number"]).status_code in (
        404,
        422,
    )


def test_a12_tax_receipt_reprint(shift):
    s = shift
    item = s.m.post(
        "/admin/menu-items",
        {
            "name": "Tax fixture",
            "price": 1005,
            "rate": 750,
            "category_id": s.menu["Classic Smash"]["category_id"],
        },
    )
    s.menu[item["name"]] = item
    o = s.g.post(
        "/orders",
        {"name": "Guest", "contact": "00000", "quote": s.quote(s.g, "Tax fixture", 2)},
    )
    oid = o["id"]
    p = "/orders/" + oid
    lid = o["rounds"][0]["lines"][0]["id"]
    for change in ({"kind": "void", "quantity": 1}, {"kind": "discount", "amount": 5}):
        o = s.m.post(
            p + "/adjustments",
            {
                "version": o["version"],
                "line_id": lid,
                "reason": "Tax example",
                **change,
            },
        )
    assert o["bill"]["tax_minor"] == 75 and o["bill"]["total_minor"] == 1075
    s.cook(oid)
    r = s.m.post(p + "/settle", s.tender(oid, 1100))
    assert r["snapshot"]["payment"]["change"] == 25
    s.m.client.patch(
        "/api/admin/menu-items/" + item["id"],
        json={"price": 2000},
        headers={"Idempotency-Key": str(uuid4())},
    ).raise_for_status()
    assert s.m.get(p + "/receipt") == r


def test_a13_a14_two_tills_and_addition(shift):
    s = shift
    o = s.order()
    oid = o["id"]
    p = "/orders/" + oid
    s.cook(oid)
    t = s.tender(oid)
    assert s.m.request(p + "/settle", {**t, "received": 0}).status_code == 422
    q = s.quote(s.m, "Still Water", 1, "pickup", oid)
    cashier = s.client("cashier")
    results = together(
        lambda: s.m.request(p + "/rounds", {"quote": q}),
        lambda: cashier.request(p + "/settle", t),
    )
    assert sorted(r.status_code for r in results) == [201, 409]
    current = s.current(oid)
    if current["stage"] == "open":
        assert current["bill"]["total_minor"] == 73000
    else:
        assert current["bill"]["total_minor"] == 65000
    other = s.order()
    oid = other["id"]
    p = "/orders/" + oid
    s.cook(oid)
    body = s.tender(oid)
    key = str(uuid4())
    second = str(uuid4())
    r = together(
        lambda: s.m.request(p + "/settle", body, key),
        lambda: cashier.request(p + "/settle", body, second),
    )
    assert sorted(x.status_code for x in r) == [201, 409]
    i = next(i for i, x in enumerate(r) if x.status_code == 201)
    winning = [s.m, cashier][i]
    assert winning.post(p + "/settle", body, [key, second][i]) == r[i].json()
    with s.owner.connect() as c:
        for table in ("payments", "receipts"):
            assert (
                c.execute(
                    text(f"select count(*) from {table} where order_id=:id"),
                    {"id": oid},
                ).scalar()
                == 1
            )


def test_a18_rollback_before_ticket(shift, monkeypatch):
    from restaurant import service

    s = shift
    _, seat = s.seat()
    oid = seat["order"]["id"]
    body = {"quote": s.quote(s.g, oid=oid, mode="dine_in")}
    path = "/orders/" + oid + "/rounds"
    key = str(uuid4())
    with monkeypatch.context() as m:

        def fail(*args):
            raise RuntimeError("simulated release failure")

        m.setattr(service, "release", fail)
        assert s.g.request(path, body, key).status_code == 500
    assert s.current(oid)["rounds"] == []
    assert len(s.g.post(path, body, key)["rounds"]) == 1


def test_a19_a20_cancel_release_zero_settlement(shift):
    s = shift
    t, seat = s.seat()
    oid = seat["order"]["id"]
    o = s.add(s.g, oid)
    tid = o["rounds"][0]["ticket_id"]
    p = "/orders/" + oid
    assert s.m.request(p + "/settle", s.tender(oid)).status_code == 409
    s.m.post("/kitchen/tickets/" + tid + "/transition", {"state": "preparing"})
    o = s.m.post(
        p + "/cancel", {"version": s.current(oid)["version"], "reason": "Party left"}
    )
    assert (
        o["stage"] == "cancel_pending"
        and next(x for x in s.m.get("/staff/tables") if x["id"] == t["id"])["visit_id"]
    )
    n = next(x for x in s.m.get("/kitchen/tickets") if x["id"] == tid)["notices"][0]
    s.m.post("/kitchen/tickets/" + tid + "/acknowledge", {"notice_ids": [n["id"]]})
    assert s.current(oid)["bill"]["balance_minor"] == 0
    empty = s.m.post("/staff/tables/" + t["id"] + "/seat", {})["order"]
    assert (
        s.m.post(
            "/orders/" + empty["id"] + "/cancel",
            {"version": empty["version"], "reason": "Empty visit"},
        )["stage"]
        == "cancelled"
    )
    s.g = s.client()
    _, seat = s.seat(t)
    oid = seat["order"]["id"]
    o = s.add(s.g, oid)
    s.cook(oid, True)
    s.m.post(
        "/orders/" + oid + "/adjustments",
        {
            "version": s.current(oid)["version"],
            "kind": "comp",
            "line_id": o["rounds"][0]["lines"][0]["id"],
            "reason": "Manager comp",
        },
    )
    assert (
        s.m.post("/orders/" + oid + "/settle", s.tender(oid))["snapshot"]["payment"][
            "applied"
        ]
        == 0
    )


def test_a21_history_filters(shift):
    s = shift
    o = s.order()
    oid = o["id"]
    s.cook(oid)
    s.m.post("/orders/" + oid + "/settle", s.tender(oid))
    with s.owner.begin() as c:
        day = c.execute(
            text(
                "update orders set created_at=now()-interval '1 day' where id=:id returning (created_at at time zone 'Asia/Karachi')::date"
            ),
            {"id": oid},
        ).scalar()
    assert [
        r["id"]
        for r in s.m.get(
            f"/staff/orders?mode=pickup&status=closed&date={day}&search="
            + o["order_number"]
        )
    ] == [oid]
    assert not s.m.get("/staff/orders?mode=dine_in&search=" + o["order_number"])
