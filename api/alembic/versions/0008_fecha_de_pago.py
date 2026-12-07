"""Fecha de pago aparte de la fecha del cargo (arreglo tras el paso 7a)

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-29

- transactions.paid_on: el día en que pagaste, cuando el banco lo da aparte (Revolut: Started
  Date en el CSV, booking_date por la API). Es lo que enseña la app del banco y lo que se ve al
  clasificar. Las cuentas, los periodos de canal y la huella siguen con booked_at (el día en que
  se cerró el cargo, a menudo el siguiente), para no duplicar ni perder nada en la frontera.
  NULL si el banco no da otra fecha (imagin) o en lo importado antes de este cambio, hasta que
  se vuelva a subir el CSV.

Sin downgrade, como las anteriores: se vuelve atrás restaurando el dump.
"""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("transactions", sa.Column("paid_on", sa.Date()))


def downgrade() -> None:
    raise RuntimeError("0008 no es reversible: restaura el dump de bin/backup-db")
