"""Windows development runner. Private state and credentials live in .local/."""

import json
import os
import secrets
import socket
import subprocess
import sys
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from urllib.parse import quote

import psycopg

root = Path(__file__).resolve().parents[1]
local = root / ".local"
local.mkdir(exist_ok=True)
config = local / "development.json"
binpath = root / "node_modules/@embedded-postgres/windows-x64/native/bin"
api = root / "apps/api"
python = sys.executable
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run(args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def api_already_running():
    conn = HTTPConnection("127.0.0.1", 8000, timeout=3)
    try:
        conn.connect()
    except ConnectionRefusedError:
        return False
    try:
        conn.request("GET", "/api/openapi.json")
        spec = conn.getresponse()
        if (
            spec.status == 200
            and json.load(spec).get("info", {}).get("title")
            == "Ember & Bun restaurant service"
        ):
            conn.request("GET", "/api/ready")
            status = conn.getresponse()
            if status.status == 200 and json.load(status).get("ready") is True:
                return True
            raise SystemExit(
                "The restaurant API is already listening on port 8000 but is not ready. Check its terminal and /api/ready."
            )
    except (HTTPException, ValueError, OSError, AttributeError):
        pass
    finally:
        conn.close()
    raise SystemExit(
        "Port 8000 is occupied by another service. Free that port before starting the restaurant API."
    )


def postgres_tools():
    for name in ("initdb.exe", "pg_ctl.exe", "postgres.exe"):
        if not (binpath / name).is_file():
            raise SystemExit(
                f"Missing PostgreSQL tool {name}. From the project root run "
                "'npm.cmd install --include=optional', then retry scripts/local.py serve."
            )


def start():
    if not config.exists():
        cfg = {
            k: secrets.token_urlsafe(32)
            for k in ["owner", "runtime", "session", "manager"]
        }
        config.write_text(json.dumps(cfg))
    cfg = json.loads(config.read_text())
    data = local / "postgres"
    if not (data / "PG_VERSION").exists():
        postgres_tools()
        pw = local / "pg-initial-password"
        try:
            pw.write_text(cfg["owner"])
            run(
                [
                    binpath / "initdb.exe",
                    "-D",
                    data,
                    "-U",
                    "restaurant_owner",
                    "--pwfile",
                    pw,
                    "-A",
                    "scram-sha-256",
                    "--locale=C",
                    "-E",
                    "UTF8",
                ]
            )
        finally:
            pw.unlink(missing_ok=True)
    try:
        with socket.create_connection(("127.0.0.1", 55432), timeout=2):
            pass
    except ConnectionRefusedError:
        postgres_tools()
        run(
            [
                binpath / "pg_ctl.exe",
                "-D",
                data,
                "-l",
                local / "postgres.log",
                "-o",
                "-p 55432 -h 127.0.0.1",
                "start",
            ],
            creationflags=CREATE_NO_WINDOW,
        )
    with psycopg.connect(
        host="127.0.0.1",
        port=55432,
        dbname="postgres",
        user="restaurant_owner",
        password=cfg["owner"],
        autocommit=True,
    ) as c:
        active_data = Path(c.execute("show data_directory").fetchone()[0])
        if active_data.resolve() != data.resolve():
            raise SystemExit(
                "Port 55432 belongs to a different PostgreSQL cluster. Check its data directory before starting this project."
            )
        if not c.execute(
            "select 1 from pg_roles where rolname='restaurant_api'"
        ).fetchone():
            c.execute(
                psycopg.sql.SQL("create role restaurant_api login password {}").format(
                    psycopg.sql.Literal(cfg["runtime"])
                )
            )
        if not c.execute(
            "select 1 from pg_database where datname='restaurant'"
        ).fetchone():
            c.execute("create database restaurant")
    return cfg


def env(cfg):
    def url(user, pw):
        return f"postgresql+psycopg://{user}:{quote(pw)}@127.0.0.1:55432/restaurant"

    return {
        **os.environ,
        "DATABASE_URL": url("restaurant_api", cfg["runtime"]),
        "MIGRATION_DATABASE_URL": url("restaurant_owner", cfg["owner"]),
        "SESSION_SECRET": cfg["session"],
        "PUBLIC_BASE_URL": os.getenv("PUBLIC_BASE_URL", "http://localhost:3000"),
        "APP_ENV": "development",
        "PYTHONPATH": str(api),
    }


def prepare(cfg, e):
    run([python, "-m", "alembic", "upgrade", "head"], cwd=api, env=e)
    with psycopg.connect(e["MIGRATION_DATABASE_URL"].replace("+psycopg", "")) as c:
        c.execute((root / "scripts/runtime-grants.sql").read_text())
        exists = c.execute(
            "select 1 from restaurant.staff_users where username='manager'"
        ).fetchone()
    owner = {**e, "DATABASE_URL": e["MIGRATION_DATABASE_URL"]}
    run([python, "-m", "restaurant.seed", "demo"], cwd=api, env=owner)
    if not exists:
        run(
            [python, "-m", "restaurant.seed", "staff", "--username", "manager"],
            cwd=api,
            env={**owner, "INITIAL_STAFF_PASSWORD": cfg["manager"]},
        )


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "serve"
    if action == "serve" and api_already_running():
        print(
            "Restaurant API is already running on port 8000. Open http://localhost:3000 for the menu."
        )
        sys.exit(0)
    cfg = start()
    e = env(cfg)
    prepare(cfg, e)
    if action == "serve":
        run(
            [
                python,
                "-m",
                "uvicorn",
                "restaurant.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
                "--no-access-log",
            ],
            cwd=api,
            env=e,
        )
    elif action == "staff":
        owner = {**e, "DATABASE_URL": e["MIGRATION_DATABASE_URL"]}
        owner.pop("INITIAL_STAFF_PASSWORD", None)
        run(
            [python, "-m", "restaurant.seed", "staff", *sys.argv[2:]],
            cwd=api,
            env=owner,
        )
    elif action == "test":
        run([python, "-m", "pytest", "-q", "tests"], cwd=api, env=e)
    elif action == "openapi":
        run(
            [
                python,
                "-c",
                "import json; from restaurant.main import app; open('openapi.json','w').write(json.dumps(app.openapi(),indent=2))",
            ],
            cwd=api,
            env=e,
        )
