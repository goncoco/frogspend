"""Periodos de canal (§5.4): un movimiento solo entra si su fecha cae en un periodo de su canal.

Así el mismo movimiento no puede llegar por CSV y por API, aunque los dos
canales lo describan con conceptos distintos y la huella no coincida.
Función pura; la BBDD garantiza que los periodos de una cuenta no se solapan.
"""
from dataclasses import dataclass
from datetime import date

from app.importing.base import ParsedRow


@dataclass(frozen=True)
class Period:
    channel: str
    valid_from: date | None  # incluido; None = desde siempre
    valid_to: date | None    # excluido; None = abierto

    def covers(self, day: date) -> bool:
        return (self.valid_from is None or self.valid_from <= day) and (self.valid_to is None or day < self.valid_to)


def split_by_channel(rows: list[ParsedRow], periods: list[Period], channel: str) -> tuple[list[ParsedRow], int]:
    """Filas que caen en un periodo de `channel` y cuántas se descartan."""
    mine = [p for p in periods if p.channel == channel]
    kept = [r for r in rows if any(p.covers(r.booked_at) for p in mine)]
    return kept, len(rows) - len(kept)
