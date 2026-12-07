"""Categorías editables: clave fija, color e icono, y desactivar como operación en bloque (paso 6b-2)

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-26

- categories.key: clave fija para saber cuál es Otros aunque se renombre. Las 15 semillas
  la reciben a mano; cualquier otra fila, 'nueva-' y 8 hex de su id.
- categories.color e icon: los elige el usuario de dos listas cerradas (CHECK). Las semillas
  arrancan con el tono y el dibujo que ya tenían en la guía.
- bulk_changes: kind admite 'deactivate', con la categoría desactivada, su destino y las
  reglas que se movieron (rule_ids) para poder devolverlas al deshacer.
- person_entries.bulk_id: la anulación y la copia que compensan un apunte de persona al
  desactivar su categoría, y las de su deshacer.

Sin downgrade, como 0002, 0004 y 0005: se vuelve atrás restaurando el dump.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, UUID

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

COLORS = ("verde", "naranja", "rosa", "indigo", "azul", "marron", "turquesa", "rojo", "violeta", "ocre", "lima", "gris")
ICONS = (
    "super", "comer-fuera", "ocio", "coche", "transporte", "piso", "viajes", "regalos", "suscripciones", "compras",
    "salud", "otros", "nomina", "alquiler", "otros-ingresos", "huella", "libro", "pesa", "camiseta", "cafe",
    "portatil", "corazon", "llave-inglesa", "avion", "mando",
)
# nombre de la semilla → (clave e icono, color)
SEEDS = {
    "Super": ("super", "verde"), "Comer fuera": ("comer-fuera", "naranja"), "Ocio": ("ocio", "rosa"),
    "Coche": ("coche", "indigo"), "Transporte": ("transporte", "azul"), "Piso": ("piso", "marron"),
    "Viajes": ("viajes", "turquesa"), "Regalos": ("regalos", "rojo"), "Suscripciones": ("suscripciones", "violeta"),
    "Compras": ("compras", "ocre"), "Salud": ("salud", "lima"), "Otros": ("otros", "gris"),
    "Nómina": ("nomina", "verde"), "Alquiler": ("alquiler", "marron"), "Otros ingresos": ("otros-ingresos", "gris"),
}


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def upgrade() -> None:
    op.add_column("categories", sa.Column("key", sa.Text()))
    op.add_column("categories", sa.Column("color", sa.Text(), nullable=False, server_default="gris"))
    op.add_column("categories", sa.Column("icon", sa.Text(), nullable=False, server_default="otros"))
    for name, (key, color) in SEEDS.items():
        op.execute(sa.text("UPDATE categories SET key = :key, color = :color, icon = :key WHERE name = :name AND is_seed")
                   .bindparams(key=key, color=color, name=name))
    op.execute("UPDATE categories SET icon = 'otros-ingresos' WHERE key IS NULL AND kind = 'income'")
    op.execute("UPDATE categories SET key = 'nueva-' || left(replace(id::text, '-', ''), 8) WHERE key IS NULL")
    op.alter_column("categories", "key", nullable=False)
    op.create_unique_constraint("categories_key", "categories", ["key"])
    op.create_check_constraint("ck_category_color", "categories", f"color IN ({_in(COLORS)})")
    op.create_check_constraint("ck_category_icon", "categories", f"icon IN ({_in(ICONS)})")

    op.add_column("bulk_changes", sa.Column("category_id", UUID(as_uuid=True), sa.ForeignKey("categories.id")))
    op.add_column("bulk_changes", sa.Column("target_category_id", UUID(as_uuid=True), sa.ForeignKey("categories.id")))
    op.add_column("bulk_changes", sa.Column("rule_ids", ARRAY(UUID(as_uuid=True))))
    op.drop_constraint("ck_bulk_kind", "bulk_changes", type_="check")
    op.create_check_constraint("ck_bulk_kind", "bulk_changes", "kind IN ('reapply', 'undo', 'deactivate')")

    op.add_column("person_entries", sa.Column("bulk_id", UUID(as_uuid=True), sa.ForeignKey("bulk_changes.id")))
    op.create_index("ix_person_entries_bulk_id", "person_entries", ["bulk_id"])


def downgrade() -> None:
    raise RuntimeError("0006 no es reversible: restaura el dump de bin/backup-db")
