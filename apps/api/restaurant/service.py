"""Transactional commands. The HTTP layer supplies one database transaction per command."""

import secrets

from .auth import attempt
from .db import digest, enc, execute, fail, is_open, one, rows, settings
from .pricing import reviewed, view


def fetch_order(c, a, oid, lock=False, turnover=False):
    if turnover:
        execute(
            c,
            """select d.id from dining_tables d join table_visits v on v.table_id=d.id
            join orders o on o.visit_id=v.id where o.id=:id for update of d""",
            id=oid,
        )
        execute(
            c,
            "select v.id from table_visits v join orders o on o.visit_id=v.id where o.id=:id for update of v",
            id=oid,
        )
    o = one(
        c, "select * from orders where id=:id" + (" for update" if lock else ""), id=oid
    )
    if a.role == "kitchen":
        fail(403, "role_denied", "Use the kitchen display to view food tickets.")
    if o and a.role == "guest":
        if a.visit_id:
            allowed = a.visit_id == o["visit_id"] and one(
                c,
                "select id from table_visits where id=:v and ended_at is null",
                v=a.visit_id,
            )
        else:
            allowed = one(
                c,
                "select 1 from guest_orders where session_id=:s and order_id=:id",
                s=a.id,
                id=oid,
            )
        if not allowed:
            o = None
    if not o:
        fail(404, "order_missing", "Order unavailable for this session.")
    return o


def kitchen_order(c, tid, turnover=False):
    found = one(
        c,
        "select r.order_id from order_rounds r join kitchen_tickets t on t.round_id=r.id where t.id=:t",
        t=tid,
    )
    if not found:
        fail(404, "ticket_missing", "Ticket unavailable.")
    oid = found["order_id"]
    if turnover:
        execute(
            c,
            "select d.id from dining_tables d join table_visits v on v.table_id=d.id join orders o on o.visit_id=v.id where o.id=:id for update of d",
            id=oid,
        )
        execute(
            c,
            "select v.id from table_visits v join orders o on o.visit_id=v.id where o.id=:id for update of v",
            id=oid,
        )
    return one(c, "select * from orders where id=:id for update", id=oid), one(
        c, "select * from kitchen_tickets where id=:t for update", t=tid
    )


def check(o, version=None, stages=("open",)):
    if version is not None and version != o["version"]:
        fail(
            409,
            "stale_bill",
            "The order changed. Review the latest bill.",
            latest_version=o["version"],
        )
    if o["stage"] not in stages:
        fail(
            409,
            "order_locked",
            "This action is unavailable at the current order stage.",
        )


def event(c, o, a, kind, **details):
    updated = one(
        c, "update orders set version=version+1 where id=:id returning *", id=o["id"]
    )
    execute(
        c,
        "insert into order_events(order_id,order_version,event_type,actor,details) values(:id,:v,:k,:a,cast(:d as jsonb))",
        id=o["id"],
        v=updated["version"],
        k=kind,
        a=a.staff,
        d=enc(details),
    )
    return updated


def add_lines(c, rid, lines, a):
    for line in lines:
        execute(
            c,
            """insert into order_lines(round_id,item_id,name,quantity,unit_net_minor,rate,options,notes,actor)
            values(:rid,:item_id,:name,:quantity,:unit_net_minor,:rate,cast(:options as jsonb),:notes,:actor)""",
            rid=rid,
            actor=a.staff,
            **{**line, "options": enc(line["options"])},
        )


def release(c, rid):
    number = one(
        c,
        "update service_counters set last_value=last_value+1 where key='queue' returning last_value",
    )["last_value"]
    return one(
        c,
        "insert into kitchen_tickets(round_id,queue_no,state) values(:r,:n,'queued') returning id,queue_no,state",
        r=rid,
        n=number,
    )


def append(c, a, o, lines):
    r = one(
        c,
        """insert into order_rounds(order_id,round_no,source,actor)
        select :id,coalesce(max(round_no),0)+1,:source,:actor from order_rounds where order_id=:id returning *""",
        id=o["id"],
        source="staff" if a.staff else "guest",
        actor=a.staff,
    )
    add_lines(c, r["id"], lines, a)
    t = release(c, r["id"]) if o["stage"] == "open" else None
    o = event(
        c, o, a, "round_accepted", round_number=r["round_no"], ticket_id=t and t["id"]
    )
    result = view(c, o, bool(a.staff))
    result.update(
        order_version=o["version"],
        round_number=r["round_no"],
        added=lines,
        ticket={"queue_number": t["queue_no"], "status": t["state"]} if t else None,
    )
    return result


def create_order(c, a, b):
    if a.role != "guest" or a.visit_id:
        fail(403, "checkout_required", "Use a pickup or preorder checkout session.")
    cart, lines = reviewed(c, a, b.quote, None)
    code = str(secrets.randbelow(900000) + 100000) if cart.mode == "dine_in" else None
    o = one(
        c,
        """insert into orders(mode,name,contact,stage,arrival_digest,policy) values(:mode,:name,:phone,:s,:code,cast(:p as jsonb)) returning *""",
        mode=cart.mode,
        name=b.name,
        phone=b.contact,
        s="waiting" if code else "open",
        code=digest(code) if code else None,
        p=enc(settings(c)),
    )
    execute(c, "insert into guest_orders values(:s,:o)", s=a.id, o=o["id"])
    result = append(c, a, o, lines)
    if code:
        result["arrival_code"] = code
    return result


def append_round(c, a, oid, b):
    o = fetch_order(c, a, oid, True)
    check(o)
    if a.role == "guest" and (not a.visit_id or a.visit_id != o["visit_id"]):
        fail(403, "visit_required", "Join the seated visit to add food.")
    _, lines = reviewed(c, a, b.quote, oid)
    return append(c, a, o, lines)


def seat(c, a, tid, b):
    a.require("foh")
    table = one(
        c, "select * from dining_tables where id=:id and active for update", id=tid
    )
    if not table:
        fail(404, "table_missing", "Table unavailable.")
    if one(
        c, "select id from table_visits where table_id=:id and ended_at is null", id=tid
    ):
        fail(409, "occupied", "Table occupied.")
    if b.order_id:
        o = fetch_order(c, a, b.order_id, True)
        if b.version is None:
            fail(422, "version_required", "Review the preorder before seating.")
        check(o, b.version, ("waiting",))
        attempt("arrival:" + str(o["id"]))
        if not secrets.compare_digest(
            o["arrival_digest"] or "", digest(b.arrival_code)
        ):
            fail(403, "arrival_code", "Check the party's arrival code.")
        s = settings(c)
        if not is_open(s):
            fail(409, "service_closed", "The kitchen is closed.")
        snapshot = view(c, o)
        active = [l for r in snapshot["rounds"] for l in r["lines"] if l["remaining"]]
        ids = sorted({l["item_id"] for l in active})
        available = rows(
            c,
            """select i.id,i.available,i.archived,g.archived as category_archived from menu_items i join menu_categories g on g.id=i.category_id
            where i.id=any(:ids) order by i.id for share of i,g""",
            ids=ids,
        )
        valid = {
            i["id"]
            for i in available
            if i["available"] and not i["archived"] and not i["category_archived"]
        }
        options = rows(
            c,
            "select * from menu_options where item_id=any(:ids) order by id for share",
            ids=ids,
        )
        option_ids = {
            str(i["id"]) for i in options if i["available"] and not i["archived"]
        }
        missing = [
            l["name"]
            for l in active
            if l["item_id"] not in valid
            or any(x["id"] not in option_ids for x in l["options"])
        ]
        if missing:
            fail(
                409,
                "preorder_review",
                "Agree a replacement or void before seating.",
                items=missing,
            )
    code = str(secrets.randbelow(900000) + 100000)
    v = one(
        c,
        "insert into table_visits(table_id,code_digest,expires) values(:t,:d,now()+interval '12 hours') returning id",
        t=tid,
        d=digest(code),
    )
    if b.order_id:
        o = one(
            c,
            "update orders set visit_id=:v,stage='open',arrival_digest=null where id=:id returning *",
            v=v["id"],
            id=o["id"],
        )
        release(c, snapshot["rounds"][0]["id"])
    else:
        o = one(
            c,
            "insert into orders(mode,visit_id,stage,policy) values('dine_in',:v,'open',cast(:p as jsonb)) returning *",
            v=v["id"],
            p=enc(settings(c)),
        )
    return {"code": code, "order": view(c, event(c, o, a, "seated"), True)}


def join(c, a, b):
    if a.role != "guest":
        fail(403, "guest_required", "Use a guest session to join a table.")
    attempt("join:" + b.locator)
    v = one(
        c,
        """select v.*,o.id as order_id from dining_tables t join table_visits v on v.table_id=t.id join orders o on o.visit_id=v.id
        where t.locator_digest=:d and t.active and v.ended_at is null and v.expires>now() and o.stage='open' for share of v,o""",
        d=digest(b.locator),
    )
    if not v or not secrets.compare_digest(v["code_digest"], digest(b.code)):
        fail(403, "join_failed", "Check the visit code with your server.")
    if a.visit_id and a.visit_id != v["id"]:
        fail(409, "visit_changed", "Start a new guest session to join this table.")
    execute(c, "update guest_sessions set visit_id=:v where id=:s", v=v["id"], s=a.id)
    execute(c, "delete from attempts where bucket=:b", b=digest("join:" + b.locator))
    return {"order_id": v["order_id"]}


def rotate(c, a, vid):
    a.require("foh")
    code = str(secrets.randbelow(900000) + 100000)
    v = one(
        c,
        "update table_visits set code_digest=:d,expires=now()+interval '12 hours' where id=:id and ended_at is null returning id",
        d=digest(code),
        id=vid,
    )
    if not v:
        fail(409, "closed_visit", "This visit has ended.")
    return {"code": code}


def end_visit(c, o):
    if o["visit_id"]:
        execute(
            c,
            "update table_visits set ended_at=now() where id=:v and ended_at is null",
            v=o["visit_id"],
        )
        execute(
            c,
            "update guest_sessions set revoked=true where visit_id=:v",
            v=o["visit_id"],
        )


def notice(c, o, t, reason, quantities):
    execute(
        c,
        "insert into kitchen_notices(ticket_id,version,reason,quantities) values(:t,:v,:r,cast(:q as jsonb))",
        t=t,
        v=o["version"] + 1,
        r=reason,
        q=enc(quantities),
    )


def adjust(c, a, oid, b):
    a.require("foh") if b.kind == "void" else a.require()
    o = fetch_order(c, a, oid, True)
    check(o, b.version)
    amount, quantity, rate = b.amount, 0, 0
    if b.kind == "charge":
        if not amount or b.line_id:
            fail(422, "charge_invalid", "Enter a positive separate charge.")
        rate = o["policy"]["charge_tax"]
    else:
        snap = view(c, o)
        pair = next(
            (
                (r, l)
                for r in snap["rounds"]
                for l in r["lines"]
                if l["id"] == b.line_id
            ),
            None,
        )
        if not pair:
            fail(422, "line_missing", "Select a line on this order.")
        r, l = pair
        if b.kind == "void":
            if r["state"] != "queued":
                a.require()
            if r["state"] in ("cancelled", "fulfilled"):
                fail(409, "handoff_complete", "Use a comp for fulfilled portions.")
            quantity, amount = b.quantity, 0
            if (
                not 0 < quantity <= l["remaining"]
                or (l["remaining"] - quantity) * l["unit_net_minor"] < l["discount"]
            ):
                fail(422, "void_invalid", "Review remaining quantity and discounts.")
            remaining = {
                str(x["id"]): x["remaining"] - (quantity if x["id"] == l["id"] else 0)
                for x in r["lines"]
            }
            if r["state"] != "queued":
                notice(c, o, r["ticket_id"], b.reason, remaining)
            if not any(remaining.values()):
                execute(
                    c,
                    "update kitchen_tickets set state='cancelled' where id=:id",
                    id=r["ticket_id"],
                )
        else:
            limit = l["discount"] if b.kind == "offset" else l["basis"] - l["discount"]
            if b.kind == "comp":
                amount = limit
            if not 0 < amount <= limit:
                fail(
                    422,
                    "discount_invalid",
                    "Enter an amount within the remaining line balance.",
                )
    d = one(
        c,
        """insert into adjustments(order_id,line_id,kind,quantity,amount,rate,reason,actor)
        values(:o,:l,:k,:q,:m,:rate,:r,:a) returning id""",
        o=oid,
        l=b.line_id,
        k=b.kind,
        q=quantity,
        m=amount,
        rate=rate,
        r=b.reason,
        a=a.id,
    )
    return view(
        c, event(c, o, a, "adjusted", adjustment_id=d["id"], reason=b.reason), True
    )


def revise(c, a, oid, b):
    a.require("foh")
    o = fetch_order(c, a, oid, True)
    check(o, b.version, ("waiting",))
    r = view(c, o)["rounds"][0]
    lines = {l["id"]: l for l in r["lines"] if l["remaining"]}
    for lid in set(b.line_ids):
        if lid not in lines:
            fail(422, "line_missing", "Select remaining preorder items.")
        execute(
            c,
            "insert into adjustments(order_id,line_id,kind,quantity,reason,actor) values(:o,:l,'void',:q,:r,:a)",
            o=oid,
            l=lid,
            q=lines[lid]["remaining"],
            r=b.reason,
            a=a.id,
        )
    if b.quote:
        _, replacement = reviewed(c, a, b.quote, oid)
        add_lines(c, r["id"], replacement, a)
    elif set(b.line_ids) == set(lines):
        execute(c, "update orders set stage='cancelled' where id=:id", id=oid)
    return view(c, event(c, o, a, "preorder_revised", reason=b.reason), True)


def transition(c, a, tid, b):
    a.require("foh") if b.state == "fulfilled" else a.require("kitchen")
    o, t = kitchen_order(c, tid)
    check(o)
    previous = {"preparing": "queued", "ready": "preparing", "fulfilled": "ready"}
    if t["state"] != previous[b.state] or (
        b.state == "fulfilled" and o["mode"] == "pickup"
    ):
        fail(409, "transition_invalid", "Refresh the ticket before handoff.")
    col = {"preparing": "started", "ready": "ready", "fulfilled": "fulfilled"}[b.state]
    execute(
        c,
        f"update kitchen_tickets set state=:s,{col}_at=now(),{col}_by=:a where id=:t",
        s=b.state,
        a=a.id,
        t=tid,
    )
    event(c, o, a, "ticket_" + b.state, ticket_id=tid)
    return {"state": b.state, "ticket_id": tid}


def outstanding(c, oid):
    return one(
        c,
        """select count(*) as n from kitchen_notices n join kitchen_tickets t on t.id=n.ticket_id
        join order_rounds r on r.id=t.round_id where r.order_id=:id and n.acknowledged_at is null""",
        id=oid,
    )["n"]


def cancel(c, a, oid, b):
    a.require("foh")
    o = fetch_order(c, a, oid, True, True)
    check(o, b.version, ("open", "waiting"))
    for r in view(c, o)["rounds"]:
        if r["started_at"]:
            a.require()
        if not r["ticket_id"] or r["state"] == "cancelled":
            continue
        if r["state"] != "queued":
            a.require()
            notice(
                c, o, r["ticket_id"], b.reason, {str(l["id"]): 0 for l in r["lines"]}
            )
        execute(
            c,
            "update kitchen_tickets set state='cancelled' where id=:id",
            id=r["ticket_id"],
        )
    stage = "cancel_pending" if outstanding(c, oid) else "cancelled"
    execute(c, "update orders set stage=:s where id=:id", s=stage, id=oid)
    if stage == "cancelled":
        end_visit(c, o)
    return view(c, event(c, o, a, "cancellation", reason=b.reason), True)


def acknowledge(c, a, tid, b):
    a.require("kitchen")
    o, t = kitchen_order(c, tid, True)
    touched = rows(
        c,
        """update kitchen_notices set acknowledged_at=now(),actor=:a where ticket_id=:t and id=any(:ids)
       and acknowledged_at is null returning id""",
        a=a.id,
        t=tid,
        ids=b.notice_ids,
    )
    if len(touched) != len(set(b.notice_ids)):
        fail(409, "notice_changed", "Refresh the outstanding corrections.")
    if o["stage"] == "cancel_pending" and not outstanding(c, o["id"]):
        execute(c, "update orders set stage='cancelled' where id=:id", id=o["id"])
        end_visit(c, o)
    event(c, o, a, "notice_acknowledged", ticket_id=tid)
    return {"acknowledged": len(touched)}


def settle(c, a, oid, b, key):
    a.require("cashier")
    o = fetch_order(c, a, oid, True, True)
    check(o, b.version)
    snap = view(c, o)
    allowed = "ready" if o["mode"] == "pickup" else "fulfilled"
    if (
        not snap["rounds"]
        or outstanding(c, oid)
        or any(r["state"] not in (allowed, "cancelled") for r in snap["rounds"])
    ):
        fail(
            409,
            "handoff_pending",
            "Finish outstanding kitchen work and corrections first.",
        )
    total = snap["bill"]["total_minor"]
    if (
        total != b.total
        or b.received < total
        or (b.tender == "terminal" and b.received != total)
    ):
        fail(422, "tender_invalid", "Review the total and enter sufficient tender.")
    payment = one(
        c,
        """insert into payments(order_id,tender,applied,received,change,actor,operation_key)
        values(:id,:t,:m,:r,:ch,:a,:k) returning tender,applied,received,change,created_at""",
        id=oid,
        t=b.tender,
        m=total,
        r=b.received,
        ch=b.received - total,
        a=a.id,
        k=key,
    )
    if o["mode"] == "pickup":
        execute(
            c,
            """update kitchen_tickets t set state='fulfilled',fulfilled_at=now(),fulfilled_by=:a from order_rounds r
            where r.id=t.round_id and r.order_id=:id and t.state='ready'""",
            id=oid,
            a=a.id,
        )
    execute(
        c, "update orders set stage='closed',billing_state='paid' where id=:id", id=oid
    )
    end_visit(c, o)
    o = event(c, o, a, "settled")
    snapshot = view(c, o, True)
    snapshot.pop("contact", None)
    snapshot.update(
        payment=payment,
        restaurant=o["policy"]["name"],
        timezone=o["policy"]["timezone"],
    )
    return one(
        c,
        "insert into receipts(order_id,snapshot) values(:o,cast(:s as jsonb)) returning receipt_no,issued_at,snapshot",
        o=oid,
        s=enc(snapshot),
    )
