"""Back up a private application schema and validate it in a new, isolated database."""

import os
import shutil
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit
from uuid import uuid4

import psycopg
from psycopg import sql


def rehearse(owner_url, backup, bin_dir=None):
    url = owner_url.replace("+psycopg", "")
    p = urlsplit(url)
    name = "restore_check_" + uuid4().hex
    # Keep passwords out of process arguments and command logs.
    env = {
        **os.environ,
        "PGHOST": p.hostname,
        "PGPORT": str(p.port or 5432),
        "PGUSER": unquote(p.username),
        "PGPASSWORD": unquote(p.password or ""),
    }
    from urllib.parse import parse_qs

    for k, v in parse_qs(p.query).items():
        if k in ("sslmode", "sslrootcert"):
            env["PG" + k.upper()] = v[0]

    def binary(n):
        if bin_dir:
            return str(Path(bin_dir) / (n + (".exe" if os.name == "nt" else "")))
        return shutil.which(n) or n

    backup = Path(backup)
    backup.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            binary("pg_dump"),
            "-Fc",
            "--schema=restaurant",
            "-f",
            backup,
            "-d",
            p.path[1:],
        ],
        env=env,
        check=True,
    )
    with psycopg.connect(url, autocommit=True) as source:
        source.execute(sql.SQL("create database {}").format(sql.Identifier(name)))
        try:
            subprocess.run(
                [
                    binary("pg_restore"),
                    "--exit-on-error",
                    "--single-transaction",
                    "--no-owner",
                    "-d",
                    name,
                    backup,
                ],
                env=env,
                check=True,
            )
            with psycopg.connect(p._replace(path="/" + name).geturl()) as restored:
                tables = source.execute(
                    "select tablename from pg_tables where schemaname='restaurant' order by tablename"
                ).fetchall()
                for (table,) in tables:
                    stmt = sql.SQL(
                        "select md5(coalesce(string_agg(to_jsonb(t)::text, '' order by to_jsonb(t)::text),'')) from restaurant.{} t"
                    ).format(sql.Identifier(table))
                    assert (
                        source.execute(stmt).fetchone()
                        == restored.execute(stmt).fetchone()
                    ), table
                seq = "select sequencename,last_value from pg_sequences where schemaname='restaurant' order by sequencename"
                assert (
                    source.execute(seq).fetchall() == restored.execute(seq).fetchall()
                )
                receipts = restored.execute(
                    "select count(*) from restaurant.receipts"
                ).fetchone()[0]
                print(
                    f"Restore verified: {len(tables)} tables, all sequences, {receipts} receipts."
                )
        finally:
            source.execute(
                sql.SQL("drop database {} with (force)").format(sql.Identifier(name))
            )


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("backup")
    p.add_argument("--bin-dir")
    a = p.parse_args()
    rehearse(os.environ["MIGRATION_DATABASE_URL"], a.backup, a.bin_dir)
