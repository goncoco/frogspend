"""Emparejar un movimiento con una persona por cómo aparece en el banco (§7.2).

Funciones puras. Un nombre del banco solo propone a la persona (se resalta en la
tarjeta); nunca la asigna sola (regla 7). El apodo no se usa para emparejar:
"Juan" casaría con cualquier Juan.
"""
import re
import unicodedata
import uuid

from app.pipeline.normalize import is_bizum

_NOT_WORD = re.compile(r"[^a-z0-9]+")
# Transferencias: "TRANSFERENCIA A/DE ..." (imagin) y "To ..." / "Payment from ..." (Revolut)
_TRANSFER = re.compile(r"TRANSFERENCIA|^To\s|^Payment from\s", re.IGNORECASE)


def normalize_name(s: str) -> str:
    """Sin acentos, en minúsculas, solo letras y números separados por un espacio."""
    plain = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode()
    return _NOT_WORD.sub(" ", plain.lower()).strip()


def alias_fits(alias_norm: str, counterparty: str) -> bool:
    """Todas las palabras del nombre guardado aparecen en la contraparte del movimiento."""
    words = set(normalize_name(counterparty).split())
    return bool(alias_norm) and all(w in words for w in alias_norm.split())


def match_person(aliases: list[tuple[uuid.UUID, str]], counterparty: str | None) -> uuid.UUID | None:
    """La única persona con algún nombre del banco que encaja. Si encajan dos, ninguna."""
    if not counterparty:
        return None
    hits = {pid for pid, alias_norm in aliases if alias_fits(alias_norm, counterparty)}
    return hits.pop() if len(hits) == 1 else None


def is_person_like(description_raw: str, bank_code: str | None = None, counterparty: str | None = None) -> bool:
    """Bizum o transferencia: los movimientos en los que la tarjeta propone personas (§6.3).

    Lo que llega por la API con tipo TRANSFER lo decide el nombre del otro lado: «From ANA
    GARCIA» lo trae y «To EUR Savings» (tu ahorro) no (medido en Revolut, 85 de 85).
    """
    if is_bizum(description_raw) or bank_code == "BIZUM":  # BIZUM: lo marca el adaptador de imagin
        return True
    if bank_code == "TRANSFER":
        return counterparty is not None
    return bool(_TRANSFER.search(description_raw.strip()))


def person_proposal(
    description_raw: str, transfer_group: uuid.UUID | None, counterparty: str | None,
    aliases: list[tuple[uuid.UUID, str]], bank_code: str | None = None,
) -> tuple[bool, uuid.UUID | None]:
    """(¿enseña botones de persona?, persona que se resalta). Un traspaso emparejado es entre
    tus cuentas: ahí no hay persona que proponer."""
    like = is_person_like(description_raw, bank_code, counterparty) and transfer_group is None
    return like, match_person(aliases, counterparty) if like else None
