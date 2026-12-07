"""Ajustes › Categorías (§6.1, paso 6b-2): crear, renombrar, color e icono, desactivar y reactivar.

Una sola ruta de escritura: todo lo que cambia una categoría pasa por aquí. Renombrar, el color
y el icono nunca tocan movimientos; desactivar los mueve a otra con sus eventos (Task 5).
"""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.domain import categories as cats
from app.models import Category, TxType

router = APIRouter()


class CategoryIn(BaseModel):
    name: str
    kind: Literal["expense", "income"]
    color: str | None = None
    icon: str | None = None


class DeactivateIn(BaseModel):
    """Desactivar y, en la misma operación, lo que se cambió en la hoja (nombre, color o icono)."""
    target_id: uuid.UUID | None = None
    name: str | None = None
    color: str | None = None
    icon: str | None = None


class CategoryPatch(BaseModel):
    name: str | None = None
    color: str | None = None
    icon: str | None = None
    active: bool | None = None


def _get(db: Session, category_id: uuid.UUID) -> Category:
    c = db.get(Category, category_id)
    if c is None:
        raise HTTPException(404, "Esa categoría no existe")
    return c


def _http(e: cats.CategoryError) -> HTTPException:
    return HTTPException(409 if isinstance(e, cats.CategoryConflict) else 422, str(e))


@router.get("/categories/manage")
def manage(db: Session = Depends(get_db)) -> list[dict]:
    """Todas, también las desactivadas, con cuántos movimientos, reglas y apuntes de Personas tienen."""
    use = cats.usage(db)
    return [
        {
            "id": str(c.id), "key": c.key, "name": c.name, "kind": c.kind.value, "active": c.active,
            "position": c.position, **cats.look(c),
            "movements": use.get(c.id, cats.Usage()).movements,
            "rules": use.get(c.id, cats.Usage()).rules,
            "entries": use.get(c.id, cats.Usage()).entries,
        }
        for c in db.scalars(select(Category).order_by(Category.kind, Category.position))
    ]


@router.post("/categories")
def create(body: CategoryIn, db: Session = Depends(get_db)) -> dict:
    try:
        c = cats.create(db, body.name, TxType(body.kind), body.color, body.icon)
    except cats.CategoryError as e:
        raise _http(e) from e
    db.commit()
    return {"id": str(c.id)}


@router.patch("/categories/{category_id}")
def patch(category_id: uuid.UUID, body: CategoryPatch, db: Session = Depends(get_db)) -> dict:
    """Nombre, color, icono y reactivar. Desactivar tiene su propio endpoint porque pide destino."""
    c = _get(db, category_id)
    if body.active is False:
        raise HTTPException(422, "Para desactivarla usa Desactivar")
    try:
        if body.active:
            cats.check_reactivate(db, c)  # todo se valida antes de escribir nada
        cats.update(db, c, body.name, body.color, body.icon)
        if body.active:
            cats.reactivate(db, c)
    except cats.CategoryError as e:
        raise _http(e) from e
    db.commit()
    return {"ok": True}


@router.post("/categories/{category_id}/deactivate")
def deactivate(category_id: uuid.UUID, body: DeactivateIn, db: Session = Depends(get_db)) -> dict:
    """Desactiva moviendo lo suyo a `target_id`. Se deshace con POST /bulk-changes/{bulk_id}/undo."""
    c = _get(db, category_id)
    target = db.get(Category, body.target_id) if body.target_id else None
    try:
        # Todo se valida antes de escribir nada: si algo no vale, no se guarda ni el nombre
        name = cats.clean_name(db, body.name, exclude=c.id) if body.name is not None else None
        cats.check_look(body.color, body.icon)
        bulk, moved = cats.deactivate(db, c, target)
        cats.update(db, c, name, body.color, body.icon)
    except cats.CategoryError as e:
        raise _http(e) from e
    db.commit()
    return {"bulk_id": str(bulk.id), "movements": moved.movements if bulk.target_category_id else 0,
            "rules": moved.rules, "entries": moved.entries}
