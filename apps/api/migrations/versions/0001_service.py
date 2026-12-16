"""Restaurant service and accounting ledger."""

from pathlib import Path

from alembic import op

revision = "0001_service"
down_revision = None


def upgrade():
    connection = op.get_bind()
    for statement in Path(__file__).with_name("0001.sql").read_text().split(";"):
        if statement.strip():
            connection.exec_driver_sql(statement)


def downgrade():
    raise RuntimeError("Restore a reviewed backup to reverse this ledger migration.")
