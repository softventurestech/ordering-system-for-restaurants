"""Run the browser suite on a disposable development installation."""

import os
import shutil
import subprocess
import time
import urllib.request
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from uuid import uuid4

import psycopg
from local import CREATE_NO_WINDOW, api, env, local, prepare, python, root, run, start
from psycopg import sql
from rehearse import rehearse


def wait_for(url):
    for _ in range(120):
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                if response.status == 200:
                    return
        except OSError:
            pass
        time.sleep(1)
    raise RuntimeError("Local test service did not become ready: " + url)


def stop(p):
    if p.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True
        )
    else:
        p.terminate()
    p.wait(timeout=20)


if __name__ == "__main__":
    cfg = start()
    e = env(cfg)
    name = "browser_" + uuid4().hex
    owner = e["MIGRATION_DATABASE_URL"].replace("+psycopg", "")
    procs = []
    with (
        TemporaryDirectory(dir=local, prefix="e2e-web-") as web,
        psycopg.connect(owner, autocommit=True) as control,
    ):
        # Next dev locks its project directory. Keep the staff preview available
        # while the browser suite points its own web server at the test API.
        shutil.copytree(
            root / "apps/web",
            web,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns(
                ".next", "node_modules", ".env*", "*.tsbuildinfo"
            ),
        )
        control.execute(sql.SQL("create database {}").format(sql.Identifier(name)))
        try:
            for k in ("DATABASE_URL", "MIGRATION_DATABASE_URL"):
                e[k] = urlsplit(e[k])._replace(path="/" + name).geturl()
            e.update(
                PUBLIC_BASE_URL="http://localhost:3051",
                API_ORIGIN="http://127.0.0.1:8051",
                E2E_PASSWORD=cfg["manager"],
                E2E_ORIGIN="http://localhost:3051",
                NEXT_TELEMETRY_DISABLED="1",
            )
            prepare(cfg, e)
            for role in ("foh", "cashier", "kitchen"):
                run(
                    [
                        python,
                        "-m",
                        "restaurant.seed",
                        "staff",
                        "--username",
                        role,
                        "--role",
                        role,
                    ],
                    cwd=api,
                    env={
                        **e,
                        "DATABASE_URL": e["MIGRATION_DATABASE_URL"],
                        "INITIAL_STAFF_PASSWORD": cfg["manager"],
                    },
                )
            with (local / "e2e-servers.log").open("w") as log:
                procs.append(
                    subprocess.Popen(
                        [
                            python,
                            "-m",
                            "uvicorn",
                            "restaurant.main:app",
                            "--port",
                            "8051",
                            "--no-access-log",
                        ],
                        cwd=api,
                        env=e,
                        stdout=log,
                        stderr=log,
                        creationflags=CREATE_NO_WINDOW,
                    )
                )
                wait_for(e["API_ORIGIN"] + "/api/ready")
                procs.append(
                    subprocess.Popen(
                        [
                            shutil.which("node"),
                            root / "node_modules/next/dist/bin/next",
                            "dev",
                            "--hostname",
                            "127.0.0.1",
                            "--port",
                            "3051",
                        ],
                        cwd=web,
                        env=e,
                        stdout=log,
                        stderr=log,
                        creationflags=CREATE_NO_WINDOW,
                    )
                )
                wait_for(e["E2E_ORIGIN"] + "/api/ready")
                run(
                    [
                        shutil.which("node"),
                        root / "node_modules/@playwright/test/cli.js",
                        "test",
                    ],
                    cwd=root,
                    env=e,
                )
            if os.getenv("PG_CLIENT_DIR") or shutil.which("pg_dump"):
                rehearse(
                    e["MIGRATION_DATABASE_URL"],
                    local / "acceptance.dump",
                    os.getenv("PG_CLIENT_DIR"),
                )
        finally:
            for p in reversed(procs):
                stop(p)
            control.execute(
                sql.SQL("drop database {} with (force)").format(sql.Identifier(name))
            )
