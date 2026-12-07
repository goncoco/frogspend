"""Adaptador de Enable Banking: sus movimientos como los mismos ParsedRow que un CSV (§5.2).

Función pura. De qué campo salen el concepto y la fecha se midió contra el CSV de
cada banco (ADR docs/decisiones/2026-11-27-concepto-y-fecha-de-la-api.md):
- Revolut: la fecha del CSV es `value_date` (98,8 %). Ningún campo trae el concepto
  del CSV, así que el concepto son las líneas de `remittance_information` unidas.
- imagin: `booking_date` (y `value_date`) coinciden con el CSV (100 %). El concepto coincide en
  el 44 %: un Bizum recibido trae la nota de quien paga y no «BIZUM RECIBIDO».

Solo entran movimientos `BOOK` de días ya cerrados (fecha anterior a hoy): así, al
apagar el sync, se sabe exactamente hasta qué día llegó. Cualquier forma inesperada
es ParserError (regla 3), con un mensaje que no lleva datos del movimiento.
"""
from datetime import date
from decimal import Decimal, InvalidOperation

from app.importing.base import ParsedRow, ParserError, api_dedup_hash

# Por banco: qué fechas se miran, en orden
_DATE_FIELDS = {
    "revolut": ("value_date", "booking_date"),
    "imagin": ("booking_date", "value_date"),
}


def _concept(t: dict) -> str:
    lines = [line.strip() for line in (t.get("remittance_information") or []) if line and line.strip()]
    return " ".join(lines)


def _raw_party(t: dict, outgoing: bool) -> str:
    return ((t.get("creditor" if outgoing else "debtor") or {}).get("name") or "").strip()


def _party(raw: str) -> str | None:
    """El otro lado: a quién pagas si sale, quién te paga si entra (nunca tú). imagin escribe la
    persona de un Bizum como «NOMBRE;APELLIDOS»: se guarda con un espacio."""
    name = " ".join(raw.replace(";", " ").split())
    return name or None


def _bank_code(bank: str, t: dict, raw_party: str) -> str | None:
    """El tipo del banco. En imagin todo llega como PMNT: un Bizum se reconoce por el «;» del nombre
    (8 de 8 medidos, 0 en lo demás) o por «BIZUM» en el texto, y se marca como BIZUM."""
    code = (t.get("bank_transaction_code") or {}).get("code") or None
    if bank == "imagin" and (";" in raw_party or "BIZUM" in _concept(t).upper()):
        return "BIZUM"
    return code


def _paid_on(bank: str, t: dict) -> date | None:
    if bank != "revolut" or not t.get("booking_date"):
        return None
    try:
        return date.fromisoformat(t["booking_date"])
    except ValueError:
        raise ParserError(f"booking_date con formato inesperado en la API de {bank}. No se importa nada.") from None


def to_parsed_rows(bank: str, txs: list[dict], today: date) -> tuple[list[ParsedRow], int]:
    """Las filas que entran y cuántas se dejan (pendientes o de un día aún abierto)."""
    fields = _DATE_FIELDS[bank]
    rows: list[ParsedRow] = []
    skipped = 0
    for i, t in enumerate(txs, start=1):
        where = f"movimiento {i} de la API de {bank}"
        ref = t.get("entry_reference")
        if not ref:
            raise ParserError(f"{where}: falta entry_reference. No se importa nada.")
        if t.get("status") != "BOOK":
            skipped += 1
            continue
        money = t.get("transaction_amount") or {}
        if money.get("currency") != "EUR":
            raise ParserError(f"{where}: divisa inesperada. No se importa nada.")
        indicator = t.get("credit_debit_indicator")
        if indicator not in ("DBIT", "CRDT"):
            raise ParserError(f"{where}: indicador de cargo o abono inesperado. No se importa nada.")
        try:
            value = Decimal(str(money.get("amount")))
        except InvalidOperation:
            raise ParserError(f"{where}: importe con formato inesperado. No se importa nada.") from None
        raw_day = next((t[f] for f in fields if t.get(f)), None)
        try:
            day = date.fromisoformat(raw_day)
        except (TypeError, ValueError):
            raise ParserError(f"{where}: fecha con formato inesperado. No se importa nada.") from None
        if day >= today:
            skipped += 1
            continue
        outgoing = indicator == "DBIT"
        amount = -abs(value) if outgoing else abs(value)
        raw_party = _raw_party(t, outgoing)
        rows.append(ParsedRow(
            booked_at=day,
            amount=amount,
            currency="EUR",
            amount_eur=amount,
            description_raw=_concept(t),
            external_id=ref,
            dedup_hash=api_dedup_hash(bank, ref),
            # Revolut: booking_date es cuándo pagaste (un día antes que el cargo en 66 de 85)
            paid_on=_paid_on(bank, t),
            counterparty=_party(raw_party),
            bank_code=_bank_code(bank, t, raw_party),
        ))
    return rows, skipped
