"""Categorías editables (paso 6b-2, spec §6.1).

Cada categoría tiene una clave fija (`key`, para saber cuál es Otros aunque se renombre) y un
color y un icono que elige el usuario de dos listas cerradas. El nombre nunca decide cómo se ve.
Nada aquí hace commit: lo hace el endpoint.
"""
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.domain.snapshot import snapshot
from app.models import (
    MAX_EXPENSE_CATEGORIES, Allocation, BulkChange, Category, ClassificationEvent, PersonEntry, Rule, Transaction,
    TxType,
)

COLORS = ("verde", "naranja", "rosa", "indigo", "azul", "marron", "turquesa", "rojo", "violeta", "ocre", "lima", "gris")
ICONS = (
    "super", "comer-fuera", "ocio", "coche", "transporte", "piso", "viajes", "regalos", "suscripciones", "compras",
    "salud", "otros", "nomina", "alquiler", "otros-ingresos", "huella", "libro", "pesa", "camiseta", "cafe",
    "portatil", "corazon", "llave-inglesa", "avion", "mando",
)
OTROS = "otros"
OTROS_INGRESOS = "otros-ingresos"
MAX_NAME = 20


class CategoryError(ValueError):
    """Un 422 con el mensaje tal cual para la app."""


class CategoryConflict(CategoryError):
    """Un 409: otra petición se adelantó."""


@dataclass(frozen=True)
class Usage:
    movements: int = 0
    rules: int = 0
    entries: int = 0

    @property
    def any(self) -> bool:
        return self.movements + self.rules + self.entries > 0


def look(c: Category | None) -> dict | None:
    """Cómo se pinta una categoría: su color y su icono."""
    return {"color": c.color, "icon": c.icon} if c is not None else None


def live_entries():
    """Las entradas de persona que cuentan hoy: ni anulaciones ni anuladas."""
    undone = aliased(PersonEntry)
    return select(PersonEntry).where(
        PersonEntry.reverts_entry_id.is_(None),
        ~select(undone.id).where(undone.reverts_entry_id == PersonEntry.id).exists(),
    )


def usage(db: Session) -> dict[uuid.UUID, Usage]:
    movements = dict(db.execute(select(Transaction.category_id, func.count()).where(Transaction.category_id.is_not(None))
                                .group_by(Transaction.category_id)).all())
    rules = dict(db.execute(select(Rule.category_id, func.count()).group_by(Rule.category_id)).all())
    live = live_entries().where(PersonEntry.category_id.is_not(None)).subquery()
    entries = dict(db.execute(select(live.c.category_id, func.count()).group_by(live.c.category_id)).all())
    ids = set(movements) | set(rules) | set(entries)
    return {i: Usage(movements.get(i, 0), rules.get(i, 0), entries.get(i, 0)) for i in ids}


def clean_name(db: Session, name: str, exclude: uuid.UUID | None = None) -> str:
    from app.domain.history import fold  # history importa look de aquí

    name = " ".join((name or "").split())
    if not name:
        raise CategoryError("Ponle un nombre")
    if len(name) > MAX_NAME:
        raise CategoryError(f"Como mucho {MAX_NAME} caracteres")
    if fold(name) == "movimiento":
        raise CategoryError("«Movimiento» ya existe: es lo que no es gasto ni ingreso")
    for c in db.scalars(select(Category)):
        if c.id != exclude and fold(c.name) == fold(name):
            raise CategoryError(f"Ya tienes una categoría «{c.name}»" + ("" if c.active else ", desactivada"))
    return name


def check_look(color: str | None, icon: str | None) -> None:
    if color is not None and color not in COLORS:
        raise CategoryError("Ese color no existe")
    if icon is not None and icon not in ICONS:
        raise CategoryError("Ese icono no existe")


def _active_expense(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Category).where(Category.kind == TxType.expense, Category.active))


def create(db: Session, name: str, kind: TxType, color: str | None = None, icon: str | None = None) -> Category:
    """Una categoría nueva, justo antes de Otros (u Otros ingresos), gris y con su icono si no se elige."""
    name = clean_name(db, name)
    check_look(color, icon)
    if kind == TxType.expense and _active_expense(db) >= MAX_EXPENSE_CATEGORIES:
        raise CategoryError(f"Ya tienes {MAX_EXPENSE_CATEGORIES} de gasto. Desactiva una para añadir otra.")
    otros = db.scalar(select(Category).where(Category.key == (OTROS if kind == TxType.expense else OTROS_INGRESOS)))
    if otros is not None and otros.kind == kind:
        position = otros.position
        for c in db.scalars(select(Category).where(Category.kind == kind, Category.position >= position)):
            c.position += 1
    else:
        position = (db.scalar(select(func.max(Category.position)).where(Category.kind == kind)) or 0) + 1
    c = Category(name=name, kind=kind, position=position, active=True,
                 color=color or "gris", icon=icon or (OTROS if kind == TxType.expense else OTROS_INGRESOS))
    db.add(c)
    db.flush()
    return c


def update(db: Session, c: Category, name: str | None = None, color: str | None = None, icon: str | None = None) -> None:
    """Renombrar y cambiar color o icono. Nunca toca movimientos: se pintan con lo de hoy."""
    clean = clean_name(db, name, exclude=c.id) if name is not None else c.name
    check_look(color, icon)
    c.name = clean
    if color is not None:
        c.color = color
    if icon is not None:
        c.icon = icon
    db.flush()


def check_reactivate(db: Session, c: Category, for_undo: bool = False) -> None:
    if not c.active and c.kind == TxType.expense and _active_expense(db) >= MAX_EXPENSE_CATEGORIES:
        if for_undo:
            raise CategoryError(f"Para deshacerlo, {c.name} tiene que volver y ya tienes {MAX_EXPENSE_CATEGORIES} de gasto. "
                                "Desactiva otra antes.")
        raise CategoryError(f"Ya tienes {MAX_EXPENSE_CATEGORIES} de gasto activas. Desactiva otra antes de activar esta.")


def reactivate(db: Session, c: Category, for_undo: bool = False) -> None:
    """Vuelve a la cuadrícula en su sitio de antes. Lo que pasó a otra al desactivarla se queda allí:
    para devolverlo está el Deshacer de la desactivación."""
    check_reactivate(db, c, for_undo)
    c.active = True
    db.flush()


def _lock(db: Session, *cs: Category | None) -> None:
    """Bloquea hasta el commit las filas de origen y destino, siempre en orden de id (así X→Y e Y→X a la
    vez no se bloquean entre sí), y las relee: lo que se valida después es lo que hay de verdad."""
    ids = sorted({c.id for c in cs if c is not None}, key=str)
    db.scalars(select(Category).where(Category.id.in_(ids)).order_by(Category.id).with_for_update()
               .execution_options(populate_existing=True)).all()


def deactivate(db: Session, c: Category, target: Category | None) -> tuple[BulkChange, Usage]:
    """Desactiva `c` como una operación en bloque (spec §6.1 y §14, paso 6b-2).

    Cada movimiento suyo pasa a `target` con su evento (`user` y el bulk_id); la división,
    Excepcional y la devolución se quedan. Todas sus reglas pasan a `target`. Cada apunte de
    persona vivo se compensa con dos entradas con su fecha original: una que lo anula y otra
    igual en `target`; el saldo y las cifras del Inicio no cambian. Sin uso, no pide destino.
    """
    _lock(db, c, target)
    if not c.active:
        raise CategoryConflict("Esa categoría ya está desactivada")
    if c.key == OTROS:
        raise CategoryError("Otros no se puede desactivar: ahí van Perdonar deuda y Me invita cuando su categoría no está")
    if c.kind == TxType.income and db.scalar(select(func.count()).select_from(Category)
                                             .where(Category.kind == TxType.income, Category.active)) <= 1:
        raise CategoryError("Necesitas al menos una categoría de ingreso activa")
    used = usage(db).get(c.id, Usage())
    if used.any:
        if target is None:
            raise CategoryError("Elige a dónde pasa lo suyo")
        if target.id == c.id or target.kind != c.kind or not target.active:
            raise CategoryError("Elige otra categoría de " + ("gasto" if c.kind == TxType.expense else "ingreso"))
    else:
        target = None

    rules = db.scalars(select(Rule).where(Rule.category_id == c.id)).all()
    bulk = BulkChange(kind="deactivate", category_id=c.id, target_category_id=target.id if target else None,
                      rule_ids=[r.id for r in rules])
    db.add(bulk)
    db.flush()
    if target is not None:
        for t in db.scalars(select(Transaction).where(Transaction.category_id == c.id)):
            allocations = db.scalars(select(Allocation).where(Allocation.transaction_id == t.id)).all()
            before = snapshot(t, allocations)
            t.category_id = target.id
            db.add(ClassificationEvent(transaction_id=t.id, actor="user", before=before, after=snapshot(t, allocations),
                                       bulk_id=bulk.id))
        for r in rules:
            r.category_id = target.id
        for e in db.scalars(live_entries().where(PersonEntry.category_id == c.id)).all():
            db.add(PersonEntry(person_id=e.person_id, kind=e.kind, amount=-e.amount, category_id=c.id, date=e.date,
                               note=e.note, reverts_entry_id=e.id, bulk_id=bulk.id))
            db.add(PersonEntry(person_id=e.person_id, kind=e.kind, amount=e.amount, category_id=target.id, date=e.date,
                               note=e.note, bulk_id=bulk.id))
    c.active = False
    db.flush()
    return bulk, used


def undo_moves(db: Session, bulk: BulkChange, undo: BulkChange) -> int:
    """Lo que no son movimientos al deshacer una desactivación: devuelve las reglas que siguen en el
    destino y rehace en la categoría de origen cada apunte cuya copia sigue viva. Las copias que el usuario
    deshizo después en la ficha no se tocan y cuentan como saltadas."""
    if bulk.target_category_id is None:
        return 0
    for r in db.scalars(select(Rule).where(Rule.id.in_(bulk.rule_ids or []))):
        if r.category_id == bulk.target_category_id:
            r.category_id = bulk.category_id
    skipped = 0
    copies = db.scalars(select(PersonEntry).where(PersonEntry.bulk_id == bulk.id, PersonEntry.reverts_entry_id.is_(None))).all()
    live = {e.id for e in db.scalars(live_entries().where(PersonEntry.bulk_id == bulk.id))}
    for e in copies:
        if e.id not in live:
            skipped += 1
            continue
        db.add(PersonEntry(person_id=e.person_id, kind=e.kind, amount=-e.amount, category_id=e.category_id, date=e.date,
                           note=e.note, reverts_entry_id=e.id, bulk_id=undo.id))
        db.add(PersonEntry(person_id=e.person_id, kind=e.kind, amount=e.amount, category_id=bulk.category_id, date=e.date,
                           note=e.note, bulk_id=undo.id))
    db.flush()
    return skipped
