"""Foto de la clasificación de un movimiento, para before/after del historial (§6.5).

La migración 0002 escribe el mismo formato en SQL para el evento "importado"
de los movimientos existentes: si cambias las claves, cambia también allí.
"""
from app.models import Allocation, Transaction


def snapshot(tx: Transaction, allocations: list[Allocation]) -> dict:
    return {
        "type": tx.type.value,
        "category_id": str(tx.category_id) if tx.category_id else None,
        "status": tx.status.value,
        "is_exceptional": tx.is_exceptional,
        "is_refund": tx.is_refund,
        "allocations": [
            {"kind": a.kind.value, "person_id": str(a.person_id) if a.person_id else None, "amount": str(a.amount)}
            for a in allocations
        ],
    }
