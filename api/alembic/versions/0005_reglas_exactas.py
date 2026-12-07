"""Reglas por concepto exacto y operaciones en bloque (paso 6b-1 de la v2)

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-13

- rules.amount: importe exacto opcional, con el signo del movimiento y nunca 0.
  Un índice único impide dos reglas exactas con el mismo concepto e importe; la API
  lo comprueba antes con un mensaje, esto es la red de seguridad.
- bulk_changes: cada operación que cambia muchos movimientos de golpe (Reaplicar y
  su deshacer). Append-only, como el historial: deshacer es otra fila con
  reverts_bulk_id. El 6b-2 ampliará el CHECK de kind.
- classification_events.bulk_id: los eventos de una operación en bloque, para dar
  su motivo en la ficha y poder deshacerla entera.

Sin downgrade, como 0002 y 0004: se vuelve atrás restaurando el dump.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("rules", sa.Column("amount", sa.Numeric(12, 2)))
    op.create_check_constraint("ck_rule_amount", "rules", "amount <> 0")
    op.execute(
        "CREATE UNIQUE INDEX ux_rules_exact ON rules (upper(matcher->>'value'), COALESCE(amount, 0)) "
        "WHERE matcher->>'op' = 'iexact'"
    )

    op.create_table(
        "bulk_changes",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("rule_id", UUID(as_uuid=True), sa.ForeignKey("rules.id")),
        sa.Column("include_manual", sa.Boolean()),
        sa.Column("reverts_bulk_id", UUID(as_uuid=True), sa.ForeignKey("bulk_changes.id"), unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("kind IN ('reapply', 'undo')", name="ck_bulk_kind"),
    )
    op.execute("""
        CREATE FUNCTION reject_bulk_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'bulk_changes es append-only: % no permitido', TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END $$;

        CREATE TRIGGER bulk_append_only BEFORE UPDATE OR DELETE ON bulk_changes
            FOR EACH ROW EXECUTE FUNCTION reject_bulk_change();
        CREATE TRIGGER bulk_no_truncate BEFORE TRUNCATE ON bulk_changes
            FOR EACH STATEMENT EXECUTE FUNCTION reject_bulk_change();
    """)

    op.add_column(
        "classification_events",
        sa.Column("bulk_id", UUID(as_uuid=True), sa.ForeignKey("bulk_changes.id")),
    )
    op.create_index("ix_classification_events_bulk_id", "classification_events", ["bulk_id"])


def downgrade() -> None:
    raise RuntimeError("0005 no es reversible: restaura el dump de bin/backup-db")
