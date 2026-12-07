"""Sync con Enable Banking: permisos del banco, pasadas y tipo del banco (paso 7a)

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-28

- bank_links: el permiso de cada cuenta (session_id, la cuenta del banco y hasta cuándo
  vale). Reautorizar actualiza la fila. Sin la clave .pem, que no está en la BBDD, un
  session_id no sirve de nada.
- sync_runs: una fila por pasada, con su motivo si falló ('limite', 'permiso', 'formato',
  'red', 'paginas', 'hueco', 'otro'). Así se sabe si hoy ya se pasó y cuántos días seguidos falla.
- transactions.bank_code: el tipo que da el banco por la API (TRANSFER, CARD_PAYMENT…);
  decide si una transferencia propone personas. NULL en lo que viene por CSV.
- Un mismo external_id (entry_reference) solo una vez por cuenta: la red del dedup de la API.

Sin downgrade, como 0002, 0004, 0005 y 0006: se vuelve atrás restaurando el dump.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "bank_links",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("account_id", UUID(as_uuid=True), sa.ForeignKey("accounts.id"), nullable=False, unique=True),
        sa.Column("session_id", sa.Text(), nullable=False),
        sa.Column("account_uid", sa.Text(), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("linked_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "sync_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("account_id", UUID(as_uuid=True), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("imported", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pending", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint(
            # COALESCE: un CHECK que da NULL cuenta como válido, y una pasada fallida necesita motivo
            "(ok AND error IS NULL) OR (NOT ok AND COALESCE(error IN ('limite','permiso','formato','red','paginas','hueco','otro'), false))",
            name="sync_runs_error_check",
        ),
    )
    op.create_index("sync_runs_account_date", "sync_runs", ["account_id", "run_date"])
    op.add_column("transactions", sa.Column("bank_code", sa.Text()))
    op.create_index(
        "transactions_account_external_id", "transactions", ["account_id", "external_id"],
        unique=True, postgresql_where=sa.text("external_id IS NOT NULL"),
    )


def downgrade() -> None:
    raise RuntimeError("0007 no es reversible: restaura el dump de bin/backup-db")
