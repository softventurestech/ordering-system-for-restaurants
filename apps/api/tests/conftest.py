"""Exercise the runtime role against a newly migrated, isolated PostgreSQL database."""

import os
import secrets
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

api = Path(__file__).resolve().parents[1]
root = api.parents[1]


def with_db(url, name):
    p = urlsplit(url)
    return urlunsplit(p._replace(path="/" + name))


@pytest.fixture(scope="session")
def installation():
    owner = os.environ["MIGRATION_DATABASE_URL"]
    runtime = os.environ["DATABASE_URL"]
    name = "acceptance_" + uuid4().hex
    control = psycopg.connect(owner.replace("+psycopg", ""), autocommit=True)
    control.execute(sql.SQL("create database {}").format(sql.Identifier(name)))
    os.environ.update(
        MIGRATION_DATABASE_URL=with_db(owner, name), DATABASE_URL=with_db(runtime, name)
    )
    try:
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"], check=True, cwd=api
        )
        from fastapi.testclient import TestClient
        from restaurant import auth, db, seed
        from restaurant.main import app
        from sqlalchemy import create_engine

        owner_engine = create_engine(
            os.environ["MIGRATION_DATABASE_URL"],
            connect_args={"options": "-c search_path=restaurant,public"},
        )
        credentials = {}
        with owner_engine.begin() as c:
            for statement in (
                (root / "scripts/runtime-grants.sql").read_text().split(";")
            ):
                if statement.strip():
                    c.exec_driver_sql(statement)
            seed.seed(c)
            for role in ("manager", "foh", "kitchen", "cashier"):
                pw = secrets.token_urlsafe(24)
                credentials[role] = pw
                db.execute(
                    c,
                    "insert into staff_users(username,password_hash,role) values(:r,:h,:r)",
                    r=role,
                    h=auth.passwords.hash(pw),
                )

        class Client:
            def __init__(self, role="guest"):
                self.client = TestClient(
                    app, base_url=auth.origin, raise_server_exceptions=False
                )
                self.client.headers.update({"origin": auth.origin})
                guest = self.get("/session")
                self.client.headers["x-csrf-token"] = guest["csrf"]
                if role != "guest":
                    staff = self.post(
                        "/staff/session",
                        {"username": role, "password": credentials[role]},
                    )
                    self.client.headers.update(
                        {"x-interface": "staff", "x-csrf-token": staff["csrf"]}
                    )

            def get(self, path):
                r = self.client.get("/api" + path)
                assert r.status_code == 200, (path, r.text)
                return r.json()

            def request(self, path, body, key=None):
                return self.client.post(
                    "/api" + path,
                    json=body,
                    headers={"Idempotency-Key": key or str(uuid4())},
                )

            def post(self, path, body, key=None):
                r = self.request(path, body, key)
                assert r.status_code in (200, 201), (path, r.status_code, r.text)
                return r.json()

        yield Client, owner_engine
        owner_engine.dispose()
        db.engine.dispose()
    finally:
        os.environ.update(MIGRATION_DATABASE_URL=owner, DATABASE_URL=runtime)
        control.execute(
            sql.SQL("drop database {} with (force)").format(sql.Identifier(name))
        )
        control.close()


@pytest.fixture
def shift(installation):
    Client, owner = installation

    class Shift:
        def __init__(self):
            self.g = Client()
            self.m = Client("manager")
            self.menu = {i["name"]: i for i in self.g.get("/menu")["items"]}

        def table(self):
            return self.m.post("/admin/tables", {"label": "Test " + uuid4().hex[:8]})

        def quote(
            self, who, name="Crispy Chicken", quantity=1, mode="pickup", oid=None
        ):
            return who.post(
                "/quotes",
                {
                    "mode": mode,
                    "order_id": oid,
                    "lines": [{"item_id": self.menu[name]["id"], "quantity": quantity}],
                },
            )["quote"]

        def order(self, mode="pickup", quantity=1):
            return self.g.post(
                "/orders",
                {
                    "name": "Test guest",
                    "contact": "000000",
                    "quote": self.quote(self.g, mode=mode, quantity=quantity),
                },
            )

        def seat(self, table=None):
            table = table or self.table()
            seat = self.m.post("/staff/tables/" + table["id"] + "/seat", {})
            self.g.post(
                "/visits/join", {"locator": table["locator"], "code": seat["code"]}
            )
            return table, seat

        def add(self, who, oid, name="Crispy Chicken", qty=1):
            return who.post(
                "/orders/" + oid + "/rounds",
                {"quote": self.quote(who, name, qty, "dine_in", oid)},
            )

        def current(self, oid):
            return self.m.get("/orders/" + oid)

        def cook(self, oid, serve=False):
            for r in self.current(oid)["rounds"]:
                path = "/kitchen/tickets/" + r["ticket_id"] + "/transition"
                if r["state"] == "queued":
                    self.m.post(path, {"state": "preparing"})
                if r["state"] in ("queued", "preparing"):
                    self.m.post(path, {"state": "ready"})
                if serve and r["state"] != "cancelled":
                    self.m.post(path, {"state": "fulfilled"})

        def tender(self, oid, received=None):
            o = self.current(oid)
            return {
                "version": o["version"],
                "total": o["bill"]["total_minor"],
                "tender": "cash",
                "received": o["bill"]["total_minor"] if received is None else received,
            }

    s = Shift()
    s.client = Client
    s.owner = owner
    return s
