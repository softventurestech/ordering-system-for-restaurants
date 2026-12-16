import os

from alembic import context
from sqlalchemy import create_engine, text

def migrate(conn):
    conn.execute(text("CREATE SCHEMA IF NOT EXISTS restaurant"))
    conn.execute(text("SET LOCAL search_path TO restaurant, public"))
    context.configure(connection=conn, version_table_schema="restaurant")
    context.run_migrations()


connection = context.config.attributes.get("connection")
if connection is not None:
    migrate(connection)
else:
    engine = create_engine(os.environ["MIGRATION_DATABASE_URL"], hide_parameters=True)
    with engine.begin() as conn:
        migrate(conn)
