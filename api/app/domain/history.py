"""Historial (§6.5): de dónde viene la clasificación actual y cómo se enseña un estado.

Funciones puras, salvo `origins`, que lee los eventos de una lista de movimientos.
"""
import unicodedata
import uuid
from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.categories import look
from app.models import BulkChange, Category, ClassificationEvent


def fold(text: str) -> str:
    """Sin acentos ni mayúsculas, igual que `_folded` hace en SQL en el router del Historial."""
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")


def origin_event(events: list[tuple[int, str, int | None]]) -> tuple[str, int | None]:
    """Actor de la clasificación que se ve hoy (`user`, `rule:<id>` o `import`) y el id de su evento.

    Recibe (id, actor, reverts_event_id) en orden de id. Un deshacer no es un origen y el
    evento que deshizo tampoco cuenta: si una regla clasificó, el usuario cambió y luego deshizo,
    lo que queda es lo que puso la regla.
    """
    reverted = {r for _, _, r in events if r is not None}
    for event_id, actor, reverts in reversed(events):
        if reverts is not None or event_id in reverted or actor == "import":
            continue
        return actor, event_id
    return "import", None


def origin_of(events: list[tuple[int, str, int | None]]) -> str:
    return origin_event(events)[0]


def state_out(snap: dict, categories: dict[uuid.UUID, Category], persons: dict[uuid.UUID, str]) -> dict:
    """Un snapshot (`app/domain/snapshot.py`) con nombres, importes en positivo y sin la fila `mine`.
    El nombre, el color y el icono son los de hoy, aunque el evento sea de antes de renombrarla."""
    category_id = snap["category_id"]
    category = categories[uuid.UUID(category_id)] if category_id else None
    return {
        "status": snap["status"],
        "type": snap["type"],
        "category_id": category_id,
        "category": category.name if category else None,
        "category_look": look(category),
        "is_exceptional": snap["is_exceptional"],
        "is_refund": snap["is_refund"],
        "persons": [
            {
                "id": a["person_id"],
                "name": persons[uuid.UUID(a["person_id"])],
                "kind": a["kind"],
                "amount": f"{abs(Decimal(a['amount'])):.2f}",
            }
            for a in snap["allocations"]
            if a["person_id"]
        ],
    }


def is_deactivate_bulk():
    """Los eventos de desactivar una categoría no son un origen: el movimiento sigue siendo de quien lo
    clasificó (una regla pasa al destino con sus movimientos). La ficha los cuenta con su motivo."""
    # Con is_not(None) delante: `NULL IN (...)` es NULL y al negarlo se perderían los eventos sin bulk
    return ClassificationEvent.bulk_id.is_not(None) & ClassificationEvent.bulk_id.in_(
        select(BulkChange.id).where(BulkChange.kind == "deactivate"))


def origins(db: Session, tx_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    events: dict[uuid.UUID, list[tuple[int, str, int | None]]] = defaultdict(list)
    rows = db.execute(
        select(ClassificationEvent.transaction_id, ClassificationEvent.id, ClassificationEvent.actor,
               ClassificationEvent.reverts_event_id)
        .where(ClassificationEvent.transaction_id.in_(tx_ids), ~is_deactivate_bulk())
        .order_by(ClassificationEvent.id)
    )
    for tx_id, event_id, actor, reverts in rows:
        events[tx_id].append((event_id, actor, reverts))
    return {tx_id: origin_of(events[tx_id]) for tx_id in tx_ids}
