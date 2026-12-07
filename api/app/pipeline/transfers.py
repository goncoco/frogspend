"""Matching de transferencias internas (§6).

Pares de movimientos en cuentas distintas, importe igual y signo opuesto,
en ventana de ±3 días naturales. Función pura sobre candidatos: la capa de
BBDD solo carga y persiste.
"""
import uuid
from dataclasses import dataclass, field
from datetime import date


@dataclass
class TransferCandidate:
    id: uuid.UUID
    account_id: uuid.UUID
    booked_at: date
    amount_eur: float  # o Decimal; solo se compara igualdad y signo


@dataclass
class TransferMatchResult:
    # Pares (id_negativo, id_positivo, transfer_group)
    matches: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID]] = field(default_factory=list)
    # Ids con varios candidatos posibles: no se emparejan, que lo decida el usuario
    ambiguous: set[uuid.UUID] = field(default_factory=set)


WINDOW_DAYS = 3


def is_transfer_candidate(description_raw: str) -> bool:
    """Un Bizum es persona-a-persona: nunca es una transferencia entre cuentas
    propias, y con importes pequeños produce falsos positivos (visto con datos
    reales: Bizum de 5€ emparejado con un ingreso ajeno de 5€)."""
    return "BIZUM" not in description_raw.upper()


def match_transfers(candidates: list[TransferCandidate]) -> TransferMatchResult:
    result = TransferMatchResult()
    negatives = sorted((c for c in candidates if c.amount_eur < 0), key=lambda c: c.booked_at)
    positives = [c for c in candidates if c.amount_eur > 0]
    used_positives: set[uuid.UUID] = set()

    for neg in negatives:
        matching = [
            pos
            for pos in positives
            if pos.id not in used_positives
            and pos.account_id != neg.account_id
            and pos.amount_eur == -neg.amount_eur
            and abs((pos.booked_at - neg.booked_at).days) <= WINDOW_DAYS
        ]
        if len(matching) == 1:
            pos = matching[0]
            used_positives.add(pos.id)
            result.matches.append((neg.id, pos.id, uuid.uuid4()))
        elif len(matching) > 1:
            # Match dudoso: no emparejar automáticamente, que lo decida el usuario
            result.ambiguous.add(neg.id)
            result.ambiguous.update(pos.id for pos in matching)

    return result
