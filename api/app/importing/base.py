"""Base de la ingesta: filas parseadas y dedup determinista.

Regla innegociable 3: los parsers fallan ruidosamente (ParserError) ante
cualquier formato inesperado. Nunca se importa en silencio algo mal interpretado.
"""
import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, time
from decimal import Decimal


class ParserError(Exception):
    """Formato inesperado en un fichero de import. Error + notificación (fase 2), nunca silencio."""


@dataclass
class ParsedRow:
    """Fila normalizada que sale de cualquier parser, independiente del banco."""

    booked_at: date
    amount: Decimal          # negativo = sale dinero
    currency: str            # divisa original del movimiento
    amount_eur: Decimal      # importe liquidado en EUR (§14.3)
    description_raw: str     # concepto del banco, sin tocar
    external_id: str | None = None
    booked_time: time | None = None  # solo para reconocer (la hora en que pagaste); fuera de la huella (§5.5)
    paid_on: date | None = None      # el día en que pagaste si el banco lo da aparte; fuera de la huella
    dedup_hash: str = field(default="", compare=False)
    counterparty: str | None = None  # solo la API: el nombre del otro lado (paso 7a)
    bank_code: str | None = None     # solo la API: el tipo del banco (TRANSFER, CARD_PAYMENT…)


_WHITESPACE = re.compile(r"\s+")


def api_dedup_hash(account_name: str, entry_reference: str) -> str:
    """Huella de un movimiento de la API: su identificador del banco, que no cambia entre pasadas."""
    return hashlib.sha256(f"api|{account_name}|{entry_reference}".encode()).hexdigest()


def _norm_desc(desc: str) -> str:
    return _WHITESPACE.sub(" ", desc.strip().upper())


def compute_dedup_hashes(account_name: str, rows: list[ParsedRow]) -> None:
    """Asigna dedup_hash a cada fila, in situ.

    sha256(account, fecha, importe, descripción normalizada, n) donde n es el
    ordinal de ocurrencia de esa tupla en el día: dos cafés idénticos el mismo
    día no colisionan (n=1, n=2), pero re-importar el mismo fichero (o dos
    exports solapados que contienen las mismas filas en el mismo orden) produce
    los mismos hashes y el UNIQUE los deduplica.
    """
    seen: dict[tuple, int] = {}
    for row in rows:
        key = (account_name, row.booked_at.isoformat(), str(row.amount), _norm_desc(row.description_raw))
        n = seen.get(key, 0) + 1
        seen[key] = n
        payload = "|".join([*map(str, key), str(n)])
        row.dedup_hash = hashlib.sha256(payload.encode()).hexdigest()
