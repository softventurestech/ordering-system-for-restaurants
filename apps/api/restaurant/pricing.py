import os

from itsdangerous import BadSignature, URLSafeTimedSerializer

from .db import fail, is_open, one, rows, secret, settings
from .models import Quote

signer = URLSafeTimedSerializer(secret, salt="restaurant-reviewed-quote")
quote_ttl = int(os.getenv("QUOTE_TTL_SECONDS", "600"))


def menu(c):
    s = settings(c)
    categories = rows(
        c, "select * from menu_categories where not archived order by position,name"
    )
    items = rows(
        c,
        """select i.* from menu_items i join menu_categories g on g.id=i.category_id
        where not i.archived and not g.archived order by i.position,i.name""",
    )
    options = rows(c, "select * from menu_options where not archived order by name")
    for item in items:
        item["options"] = [o for o in options if o["item_id"] == item["id"]]
    return {"settings": s, "open": is_open(s), "categories": categories, "items": items}


def price(c, cart):
    config = settings(c)
    if not is_open(config):
        fail(409, "service_closed", "The kitchen is closed for new orders.")
    ids = sorted(set(line.item_id for line in cart.lines))
    items = {
        r["id"]: r
        for r in rows(
            c,
            """select i.* from menu_items i join menu_categories g on i.category_id=g.id
       where i.id=any(:ids) and not g.archived order by i.id for share of i,g""",
            ids=ids,
        )
    }
    options = {
        r["id"]: r
        for r in rows(
            c,
            "select * from menu_options where item_id=any(:ids) order by id for share",
            ids=ids,
        )
    }
    result = []
    for line in cart.lines:
        i = items.get(line.item_id)
        if not i or not i["available"] or i["archived"]:
            fail(
                409,
                "unavailable",
                f"{i['name'] if i else 'An item'} is unavailable. Review your bag.",
            )
        chosen = sorted(set(line.options))
        if (
            len(chosen) != len(line.options)
            or not i["min_options"] <= len(chosen) <= i["max_options"]
        ):
            fail(422, "option_count", f"Review the available options for {i['name']}.")
        snapshots = []
        for opt in chosen:
            o = options.get(opt)
            if not o or o["item_id"] != i["id"] or o["archived"] or not o["available"]:
                fail(
                    409, "option_unavailable", f"An option for {i['name']} has changed."
                )
            snapshots.append({"id": str(opt), "name": o["name"], "delta": o["delta"]})
        unit = i["price"] + sum(o["delta"] for o in snapshots)
        result.append(
            {
                "item_id": str(i["id"]),
                "name": i["name"],
                "quantity": line.quantity,
                "unit_net_minor": unit,
                "options": snapshots,
                "rate": i["rate"],
                "notes": line.notes,
            }
        )
    return result


def make_quote(c, a, cart):
    lines = price(c, cart)
    basis = sum(l["quantity"] * l["unit_net_minor"] for l in lines)
    taxes = one(
        c,
        "select sum(line_tax(basis,rate))::bigint as tax from unnest(cast(:bases as bigint[]),cast(:rates as integer[])) as lines(basis,rate)",
        bases=[l["quantity"] * l["unit_net_minor"] for l in lines],
        rates=[l["rate"] for l in lines],
    )["tax"]
    s = settings(c)
    if cart.order_id:
        s = one(c, "select policy from orders where id=:id", id=cart.order_id)["policy"]
    payload = {
        "actor": a.scope,
        "cart": cart.model_dump(mode="json"),
        "lines": lines,
        "currency": s["currency"],
        "scale": s["scale"],
    }
    return {
        "lines": lines,
        "subtotal_minor": basis,
        "tax_minor": taxes,
        "total_minor": basis + taxes,
        "currency": s["currency"],
        "scale": s["scale"],
        "quote": signer.dumps(payload),
        "expires_in": quote_ttl,
    }


def reviewed(c, a, token, target):
    try:
        p = signer.loads(token, max_age=quote_ttl)
    except BadSignature:
        fail(409, "quote_expired", "Review a fresh quote before submitting.")
    cart = Quote.model_validate(p["cart"])
    if p["actor"] != a.scope or cart.order_id != target:
        fail(403, "wrong_quote", "This quote belongs to another cart or session.")
    lines = price(c, cart)
    s = (
        settings(c)
        if not target
        else one(c, "select policy from orders where id=:id", id=target)["policy"]
    )
    if lines != p["lines"] or (p["currency"], p["scale"]) != (
        s["currency"],
        s["scale"],
    ):
        fail(
            409,
            "quote_changed",
            "Menu prices or options changed. Review the new quote.",
        )
    return cart, lines


def view(c, o, private=False):
    rounds = rows(
        c,
        """select r.*,t.id ticket_id,t.queue_no,t.state,t.released_at,t.started_at,t.ready_at,t.fulfilled_at
        from order_rounds r left join kitchen_tickets t on r.id=t.round_id where r.order_id=:id order by r.round_no""",
        id=o["id"],
    )
    lines = rows(
        c,
        """select l.* from priced_lines l join order_rounds r on r.id=l.round_id where r.order_id=:id
       order by l.accepted_at,l.id""",
        id=o["id"],
    )
    adj = rows(
        c,
        "select * from adjustments where order_id=:id order by created_at,id",
        id=o["id"],
    )
    if not private:
        for line in lines:
            line.pop("actor", None)
        for change in adj:
            change.pop("actor", None)
            change.pop("reason", None)
    for r in rounds:
        r["lines"] = [l for l in lines if l["round_id"] == r["id"]]
        if not private:
            r.pop("actor", None)
    result = one(
        c,
        'select id,order_number,mode,stage,billing_state,version,created_at,visit_id,"table",summary,bill from order_summary where id=:id',
        id=o["id"],
    )
    result.update(rounds=rounds, adjustments=adj)
    if private:
        result.update(
            name=o["name"],
            contact=o["contact"],
            events=rows(
                c,
                "select * from order_events where order_id=:id order by order_version",
                id=o["id"],
            ),
        )
    return result
