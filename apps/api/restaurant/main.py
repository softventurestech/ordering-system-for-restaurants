import asyncio
import json
import logging
from datetime import date as CalendarDate
from uuid import UUID

from fastapi import FastAPI, Header, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.concurrency import run_in_threadpool

from . import admin, auth, deals, projections
from . import service as svc
from .db import cipher, digest, enc, engine, execute, fail, one, rows
from .models import (
    Adjustment,
    Cancel,
    Checkout,
    Confirm,
    Join,
    Login,
    Notice,
    Quote,
    Revision,
    Seat,
    Settle,
    Transition,
)
from .pricing import make_quote, menu, view
from .responses import Accepted, Menu, Order, Quoted

app = FastAPI(
    title="Ember & Bun restaurant service",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
log = logging.getLogger("restaurant.commands")


@app.middleware("http")
async def private_api(req, call_next):
    if (
        req.method not in ("GET", "HEAD", "OPTIONS")
        and req.headers.get("origin") != auth.origin
    ):
        return JSONResponse(
            {
                "detail": {
                    "code": "origin_denied",
                    "message": "Reload from the restaurant website.",
                }
            },
            403,
        )
    result = await call_next(req)
    result.headers["Cache-Control"] = "private, no-store"
    result.headers["X-Content-Type-Options"] = "nosniff"
    return result


@app.exception_handler(IntegrityError)
async def integrity(req, exc):
    return JSONResponse(
        {
            "detail": {
                "code": "constraint_conflict",
                "message": "Check required fields, unique names and referenced records.",
            }
        },
        409,
    )


@app.get("/api/live")
def live():
    return {"live": True}


@app.get("/api/ready")
def ready():
    with engine.connect() as c:
        if not one(
            c, "select 1 from alembic_version where version_num='0002_projections'"
        ):
            fail(503, "migration_pending", "Database migration pending.")
    return {"ready": True}


@app.get("/api/session")
def session(req: Request, response: Response):
    with engine.begin() as c:
        return auth.bootstrap(c, req, response)


@app.post("/api/staff/session")
def login(req: Request, response: Response, b: Login):
    with engine.begin() as c:
        auth.csrf(auth.actor(c, req), req)
        return auth.login(c, b, req, response)


@app.delete("/api/staff/session")
def logout(req: Request, response: Response):
    with engine.begin() as c:
        a = auth.actor(c, req, True)
        auth.csrf(a, req)
        execute(
            c, "update staff_sessions set revoked=true where id=:id", id=a.session_id
        )
        response.delete_cookie("staff")
        return {"signed_out": True}


def read(req, fn, staff=False):
    with engine.begin() as c:
        c.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        return fn(c, auth.actor(c, req, staff))


def command(req, b, key, fn, status=200, staff=False):
    if not key or len(key) > 160:
        fail(422, "key_required", "Provide an Idempotency-Key for this command.")
    path = req.url.path
    request_hash = digest(enc({"path": path, "method": req.method, "body": b}))
    kind = path.rsplit("/", 1)[-1]
    for retry in range(3):
        try:
            with engine.begin() as c:
                a = auth.actor(c, req, staff)
                auth.csrf(a, req)
                params = {"a": a.scope, "t": kind, "k": key}
                claim = one(
                    c,
                    """insert into command_results(actor_scope,command_type,key,request_hash)
                    values(:a,:t,:k,:h) on conflict do nothing returning key""",
                    **params,
                    h=request_hash,
                )
                if not claim:
                    prior = one(
                        c,
                        "select * from command_results where actor_scope=:a and command_type=:t and key=:k",
                        **params,
                    )
                    if prior["request_hash"] != request_hash:
                        fail(
                            409,
                            "key_conflict",
                            "The request changed under an existing operation key.",
                        )
                    return JSONResponse(
                        json.loads(cipher.decrypt(prior["result"].encode())),
                        prior["status"],
                    )
                result = fn(c, a)
                execute(
                    c,
                    "update command_results set result=:r,status=:s where actor_scope=:a and command_type=:t and key=:k",
                    **params,
                    r=cipher.encrypt(enc(result).encode()).decode(),
                    s=status,
                )
            log.info(
                "committed command=%s order=%s",
                kind,
                result.get("id", result.get("order_id", "")),
            )
            return JSONResponse(jsonable_encoder(result), status)
        except OperationalError as ex:
            if (
                getattr(ex.orig, "sqlstate", None) not in ("40001", "40P01")
                or retry == 2
            ):
                raise


@app.get("/api/menu", response_model=Menu)
def get_menu():
    with engine.begin() as c:
        return menu(c)


@app.get("/api/table-links/{locator}")
def scan(locator: str):
    with engine.begin() as c:
        t = one(
            c,
            "select label from dining_tables where active and locator_digest=:d",
            d=digest(locator),
        )
        if not t:
            fail(404, "table_missing", "This table link has expired.")
        return t


@app.post("/api/visits/join")
def join(req: Request, b: Join, key: str = Header(alias="Idempotency-Key")):
    return command(req, b, key, lambda c, a: svc.join(c, a, b))


@app.post("/api/quotes", response_model=Quoted)
def quote(req: Request, b: Quote):
    with engine.begin() as c:
        a = auth.actor(c, req)
        auth.csrf(a, req)
        if b.order_id:
            o = svc.fetch_order(c, a, b.order_id)
            if o["mode"] != b.mode:
                fail(409, "mode_changed", "Use the order's service mode.")
            svc.check(o, stages=("open", "waiting") if a.staff else ("open",))
        return make_quote(c, a, b)


@app.post("/api/orders", status_code=201, response_model=Accepted)
def order(req: Request, b: Checkout, key: str = Header(alias="Idempotency-Key")):
    return command(req, b, key, lambda c, a: svc.create_order(c, a, b), 201)


@app.get("/api/orders/{oid}", response_model=Order, response_model_exclude_unset=True)
def detail(oid: UUID, req: Request):
    return read(req, lambda c, a: view(c, svc.fetch_order(c, a, oid), bool(a.staff)))


@app.post("/api/orders/{oid}/rounds", status_code=201, response_model=Accepted)
def rounds(
    oid: UUID, req: Request, b: Confirm, key: str = Header(alias="Idempotency-Key")
):
    return command(req, b, key, lambda c, a: svc.append_round(c, a, oid, b), 201)


@app.post("/api/staff/tables/{tid}/seat", status_code=201)
def seat(tid: UUID, req: Request, b: Seat, key: str = Header(alias="Idempotency-Key")):
    return command(req, b, key, lambda c, a: svc.seat(c, a, tid, b), 201, True)


@app.post("/api/staff/visits/{vid}/rotate-code")
def rotate(vid: UUID, req: Request, key: str = Header(alias="Idempotency-Key")):
    return command(req, {}, key, lambda c, a: svc.rotate(c, a, vid), staff=True)


@app.post("/api/orders/{oid}/adjustments", status_code=201)
def adjust(
    oid: UUID, req: Request, b: Adjustment, key: str = Header(alias="Idempotency-Key")
):
    return command(req, b, key, lambda c, a: svc.adjust(c, a, oid, b), 201, True)


@app.post("/api/orders/{oid}/revise-preorder")
def revise(
    oid: UUID, req: Request, b: Revision, key: str = Header(alias="Idempotency-Key")
):
    return command(req, b, key, lambda c, a: svc.revise(c, a, oid, b), staff=True)


@app.post("/api/orders/{oid}/cancel")
def cancel(
    oid: UUID, req: Request, b: Cancel, key: str = Header(alias="Idempotency-Key")
):
    return command(req, b, key, lambda c, a: svc.cancel(c, a, oid, b), staff=True)


@app.post("/api/orders/{oid}/settle", status_code=201)
def settle(
    oid: UUID, req: Request, b: Settle, key: str = Header(alias="Idempotency-Key")
):
    return command(req, b, key, lambda c, a: svc.settle(c, a, oid, b, key), 201, True)


@app.get("/api/orders/{oid}/receipt")
def receipt(oid: UUID, req: Request):
    def get(c, a):
        if a.staff:
            a.require("cashier")
        svc.fetch_order(c, a, oid)
        r = one(
            c,
            "select receipt_no,issued_at,snapshot from receipts where order_id=:id",
            id=oid,
        )
        if not r:
            fail(404, "no_receipt", "The bill has not been settled.")
        if not a.staff:
            s = r["snapshot"]
            for k in ("events", "contact"):
                s.pop(k, None)
            for change in s["adjustments"]:
                change.pop("actor", None)
                change.pop("reason", None)
            for rd in s["rounds"]:
                rd.pop("actor", None)
                for line in rd["lines"]:
                    line.pop("actor", None)
        return r

    return read(req, get)


@app.get("/api/staff/orders")
def orders(
    req: Request,
    mode: str = "",
    table: str = "",
    search: str = "",
    date: CalendarDate | None = None,
    status: str = "",
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
):
    return read(
        req,
        lambda c, a: projections.dashboard(
            c, a, mode, table, search, date, status, offset, limit
        ),
        True,
    )


@app.get("/api/staff/tables")
def tables(req: Request):
    return read(req, projections.tables, True)


@app.get("/api/kitchen/tickets")
def tickets(req: Request):
    return read(req, projections.tickets, True)


@app.post("/api/kitchen/tickets/{tid}/transition")
def transition(
    tid: UUID, req: Request, b: Transition, key: str = Header(alias="Idempotency-Key")
):
    return command(req, b, key, lambda c, a: svc.transition(c, a, tid, b), staff=True)


@app.post("/api/kitchen/tickets/{tid}/acknowledge")
def acknowledge(
    tid: UUID, req: Request, b: Notice, key: str = Header(alias="Idempotency-Key")
):
    return command(req, b, key, lambda c, a: svc.acknowledge(c, a, tid, b), staff=True)


@app.get("/api/staff/events")
async def events(req: Request):
    def cursor():
        return read(
            req,
            lambda c, a: one(c, "select coalesce(max(id),0) as id from order_events")[
                "id"
            ],
            True,
        )

    initial = await run_in_threadpool(cursor)

    async def stream():
        last = initial
        yield f"event: connected\ndata: {last}\n\n"
        while not await req.is_disconnected():
            await asyncio.sleep(2)
            now = await run_in_threadpool(cursor)
            if now != last:
                last = now
                yield f'id: {now}\ndata: {{"refresh":true}}\n\n'
            else:
                yield ": keepalive\n\n"

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )


@app.post("/api/admin/deals", status_code=201)
def create_deal(
    req: Request, b: deals.DealEdit, key: str = Header(alias="Idempotency-Key")
):
    return command(req, b, key, lambda c, a: deals.save_deal(c, a, None, b), 201, True)


@app.patch("/api/admin/deals/{ident}")
def update_deal(
    req: Request,
    ident: UUID,
    b: deals.DealEdit,
    key: str = Header(alias="Idempotency-Key"),
):
    return command(
        req, b, key, lambda c, a: deals.save_deal(c, a, ident, b), staff=True
    )


@app.get("/api/admin/{resource}")
def config(req: Request, resource: str):
    def get(c, a):
        a.require()
        table, _ = admin.resource(resource)
        return [admin.safe(x) for x in rows(c, f"select * from {table}")]

    return read(req, get, True)


@app.post("/api/admin/{resource}", status_code=201)
def create_config(
    req: Request,
    resource: str,
    b: admin.ConfigEdit,
    key: str = Header(alias="Idempotency-Key"),
):
    return command(
        req, b, key, lambda c, a: admin.edit(c, a, resource, None, b), 201, True
    )


@app.patch("/api/admin/{resource}/{ident}")
def update_config(
    req: Request,
    resource: str,
    ident: str,
    b: admin.ConfigEdit,
    key: str = Header(alias="Idempotency-Key"),
):
    if resource != "settings":
        try:
            UUID(ident)
        except ValueError:
            fail(422, "invalid_resource_id", "Select an existing resource.")
    return command(
        req, b, key, lambda c, a: admin.edit(c, a, resource, ident, b), staff=True
    )


@app.post("/api/admin/tables/{tid}/rotate-qr")
def rotate_qr(tid: UUID, req: Request, key: str = Header(alias="Idempotency-Key")):
    def change(c, a):
        a.require()
        r = one(
            c,
            "update dining_tables set locator_cipher=:locator_cipher,locator_digest=:locator_digest where id=:t returning *",
            t=tid,
            **admin.locator(),
        )
        if not r:
            fail(404, "table_missing", "Table unavailable.")
        return admin.safe(r)

    return command(req, {}, key, change, staff=True)
