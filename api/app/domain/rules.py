"""Reglas por concepto exacto (§6.4, ADR 2026-11-13-reglas-por-concepto-exacto).

Una regla es «el concepto es exactamente X», con importe exacto opcional. La crean la
tarjeta y Ajustes › Reglas, y las dos pasan por aquí para el formato y los duplicados.
"""
import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Rule


def _eur(x: Decimal) -> str:
    return f"{x:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def exact_matcher(concept: str) -> dict:
    return {"field": "normalized", "op": "iexact", "value": concept}


def duplicate_message(db: Session, concept: str, amount: Decimal | None, exclude: uuid.UUID | None = None) -> str | None:
    """El mensaje para la app si ya hay una regla exacta con ese concepto y ese importe."""
    stmt = select(Rule.active).where(
        Rule.matcher["op"].astext == "iexact",
        func.upper(Rule.matcher["value"].astext) == concept.upper(),
        Rule.amount.is_(None) if amount is None else Rule.amount == amount,
    )
    if exclude is not None:
        stmt = stmt.where(Rule.id != exclude)
    active = db.scalar(stmt.limit(1))
    if active is None:
        return None
    msg = f"Ya tienes una regla para «{concept}»" + (f" de {_eur(abs(amount))} €" if amount is not None else "")
    # Una desactivada no sale en la lista de arriba: si no se dice, no se entiende el error
    return msg if active else f"{msg}, desactivada. Actívala en Ajustes › Reglas."
