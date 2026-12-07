"""Personas: nombres del banco y entradas append-only (paso 4 de la v2)

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-13

- person_entry_kind: 'cash_payment' pasa a 'adjustment' (Ajustar cuentas) y
  'written_off' a 'forgiven' (Perdonar deuda). Nuevo 'treated' (Me invita).
- person_entries es append-only, como el historial: deshacer es una entrada nueva
  con reverts_entry_id y el importe cambiado de signo. Una entrada nunca vale 0.
- person_aliases: los nombres con los que una persona aparece en el banco. Uno
  solo puede ser de una persona. created_event_id es la clasificación en la que
  se aprendió, para que deshacerla lo quite.
- Apodos únicos sin distinguir mayúsculas.

Sin downgrade, como 0002: se vuelve atrás restaurando el dump.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE person_entry_kind RENAME VALUE 'cash_payment' TO 'adjustment'")
    op.execute("ALTER TYPE person_entry_kind RENAME VALUE 'written_off' TO 'forgiven'")
    op.execute("ALTER TYPE person_entry_kind ADD VALUE 'treated'")

    op.add_column(
        "person_entries",
        sa.Column("reverts_entry_id", UUID(as_uuid=True), sa.ForeignKey("person_entries.id"), unique=True),
    )
    op.create_check_constraint("ck_person_entry_amount", "person_entries", "amount <> 0")
    op.execute("""
        CREATE FUNCTION reject_entry_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'person_entries es append-only: % no permitido', TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END $$;

        CREATE TRIGGER entries_append_only BEFORE UPDATE OR DELETE ON person_entries
            FOR EACH ROW EXECUTE FUNCTION reject_entry_change();
        CREATE TRIGGER entries_no_truncate BEFORE TRUNCATE ON person_entries
            FOR EACH STATEMENT EXECUTE FUNCTION reject_entry_change();
    """)

    op.create_table(
        "person_aliases",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("person_id", UUID(as_uuid=True), sa.ForeignKey("persons.id"), nullable=False, index=True),
        sa.Column("alias", sa.Text(), nullable=False),
        sa.Column("alias_norm", sa.Text(), nullable=False, unique=True),
        sa.Column("created_event_id", sa.BigInteger(), sa.ForeignKey("classification_events.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.execute("CREATE UNIQUE INDEX ux_persons_name_ci ON persons (lower(name))")


def downgrade() -> None:
    raise RuntimeError("0004 no es reversible: restaura el dump de bin/backup-db")
