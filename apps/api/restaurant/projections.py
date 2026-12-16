from .db import rows, settings


def dashboard(c, a, mode, table, search, date, status, offset, limit):
    a.require("foh", "cashier")
    query = "select o.* from order_summary o where true"
    params = {}
    for value, clause, name in [
        (mode, "o.mode=:mode", "mode"),
        (table, "o.table=:label", "label"),
        (date, "(o.created_at at time zone :zone)::date=:day", "day"),
    ]:
        if value:
            query += " and " + clause
            params[name] = value
    if date:
        params["zone"] = settings(c)["timezone"]
    if search:
        query += " and (o.order_number ilike :search or o.name ilike :search)"
        params["search"] = "%" + search + "%"
    if status == "ready":
        query += " and o.stage='open' and o.summary='Ready'"
    elif status == "closed":
        query += " and o.stage in ('closed','cancelled')"
    elif status == "open":
        query += " and o.stage in ('open','cancel_pending')"
    elif status in ("open", "waiting"):
        query += " and o.stage=:stage"
        params["stage"] = status
    return rows(
        c,
        query + " order by o.created_at desc,o.id limit :lim offset :off",
        **params,
        lim=limit,
        off=offset,
    )


def tables(c, a):
    a.require("foh", "cashier")
    return rows(
        c,
        """select d.id,d.label,d.active,v.id as visit_id,v.opened_at,o.id as order_id,o.bill
      from dining_tables d left join table_visits v on v.table_id=d.id and v.ended_at is null left join order_summary o on o.visit_id=v.id
      where d.active or v.id is not null order by d.label""",
    )


def tickets(c, a):
    a.require("kitchen", "foh")
    result = rows(
        c,
        """select t.*,r.round_no,r.order_id,o.order_no,o.mode,d.label as table from kitchen_tickets t
      join order_rounds r on r.id=t.round_id join orders o on o.id=r.order_id left join table_visits v on v.id=o.visit_id
      left join dining_tables d on d.id=v.table_id where t.state in ('queued','preparing','ready')
      or exists(select 1 from kitchen_notices n where n.ticket_id=t.id and n.acknowledged_at is null)
      order by case t.state when 'queued' then 1 when 'preparing' then 2 else 3 end,
      case when t.state='preparing' then t.started_at end,t.queue_no""",
    )
    pos = 0
    for t in result:
        if t["state"] == "queued":
            pos += 1
            t["position"] = pos
        t["lines"] = rows(
            c,
            """select l.name,l.options,l.notes,l.remaining as quantity from priced_lines l where l.round_id=:r order by l.accepted_at,l.id""",
            r=t["round_id"],
        )
        t["notices"] = rows(
            c,
            "select id,reason,quantities,created_at from kitchen_notices where ticket_id=:t and acknowledged_at is null",
            t=t["id"],
        )
    return result
