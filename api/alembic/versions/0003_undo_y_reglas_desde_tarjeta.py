"""Deshacer como evento y reglas creadas desde la tarjeta (paso 3 de la v2)

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-13

- classification_events.reverts_event_id: el evento que deshace a otro apunta a él,
  para que el historial diga "deshecho" en vez de enseñar dos cambios sueltos.
- rules.created_event_id: la clasificación en la que el usuario creó la regla. Deshacer esa
  clasificación quita también la regla.
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "classification_events",
        sa.Column("reverts_event_id", sa.BigInteger, sa.ForeignKey("classification_events.id"), nullable=True),
    )
    op.add_column(
        "rules",
        sa.Column("created_event_id", sa.BigInteger, sa.ForeignKey("classification_events.id"), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("rules", "created_event_id")
    op.drop_column("classification_events", "reverts_event_id")
