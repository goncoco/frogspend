"""Pista de la tarjeta Clasificar (§6.3): "N veces aquí · la última en X".

Función pura: la capa de API carga las filas y aquí solo se agrupan. La pista se
resalta en la app y nunca se aplica sola (regla 7).
"""
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.models import TxType
from app.pipeline.normalize import concept_of


@dataclass(frozen=True)
class HintRow:
    id: Any
    key: str
    booked_at: date
    seq: int  # desempate dentro del mismo día: orden de alta
    classified: bool
    type: TxType
    category_id: Any
    is_refund: bool


@dataclass
class Hint:
    seen: int
    last_type: TxType | None = None
    last_category_id: Any = None
    last_is_refund: bool = False


def hint_key(description_raw: str) -> str:
    """Mismo comercio = mismo concepto normalizado, sin distinguir mayúsculas."""
    return concept_of(description_raw)


def compute_hints(targets: list[HintRow], rows: list[HintRow]) -> dict[Any, Hint]:
    by_key: dict[str, list[HintRow]] = {}
    for r in rows:
        by_key.setdefault(r.key, []).append(r)
    latest: dict[str, HintRow] = {}
    for key, group in by_key.items():
        done = [r for r in group if r.classified]
        if done:
            latest[key] = max(done, key=lambda r: (r.booked_at, r.seq))

    result = {}
    for t in targets:
        seen = sum(1 for r in by_key.get(t.key, []) if r.id != t.id)
        last = latest.get(t.key)
        if last is not None and last.id == t.id:
            last = None  # un movimiento ya clasificado no es pista de sí mismo
        result[t.id] = Hint(
            seen=seen,
            last_type=last.type if last else None,
            last_category_id=last.category_id if last else None,
            last_is_refund=last.is_refund if last else False,
        )
    return result
