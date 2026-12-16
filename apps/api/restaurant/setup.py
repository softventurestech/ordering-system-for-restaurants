"""One-time provisioning and migration job for Compose or a managed database."""

import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from .auth import passwords
from .db import execute, one
from .seed import seed


def provision():
    owner = os.environ["MIGRATION_DATABASE_URL"]
    runtime = make_url(os.environ["DATABASE_URL"])
    if (runtime.username or "").partition(".")[0] != "restaurant_api":
        raise RuntimeError("Provision the documented restaurant_api runtime role.")
    development = os.getenv("APP_ENV") == "development"
    manager = os.getenv("INITIAL_STAFF_USER", "manager")
    root = Path(__file__).resolve().parents[1]
    command.upgrade(Config(str(root / "alembic.ini")), "head")
    db = create_engine(
        owner,
        hide_parameters=True,
        connect_args={"options": "-c search_path=restaurant,public"},
    )
    grants = root / "runtime-grants.sql"
    if not grants.exists():
        grants = root.parents[1] / "scripts/runtime-grants.sql"
    with db.begin() as c:
        if development and not one(
            c, "select 1 from pg_roles where rolname='restaurant_api'"
        ):
            stmt = sql.SQL("create role restaurant_api login password {}").format(
                sql.Literal(runtime.password)
            )
            c.connection.driver_connection.execute(stmt)
        for statement in grants.read_text().split(";"):
            if statement.strip():
                c.exec_driver_sql(statement)
        if not one(c, "select id from staff_users limit 1"):
            pw = os.environ["INITIAL_STAFF_PASSWORD"]
            if len(pw) < 12:
                raise RuntimeError(
                    "Provide a manager password of at least 12 characters"
                )
            execute(
                c,
                "insert into staff_users(username,role,password_hash) values(:u,'manager',:h)",
                u=manager,
                h=passwords.hash(pw),
            )
        if development:
            seed(c)


if __name__ == "__main__":
    provision()
