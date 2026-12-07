"""Normalización de conceptos y extracción de counterparty (§5.1).

Funciones puras: se testean sin BBDD.
"""
import re

# Prefijos de ruido típicos de los bancos españoles delante del comercio real
_PREFIXES = re.compile(
    r"^(COMPRA\s+TARJ\.?|COMPRA\s+EN|PAGO\s+EN|COMPRA|RECIBO\s+DE|RECIBO)\s+",
    re.IGNORECASE,
)
_WHITESPACE = re.compile(r"\s+")

# Bizum: "BIZUM DE JUAN PEREZ", "BIZUM A MARIA LOPEZ, CONCEPTO cena"
_BIZUM = re.compile(r"BIZUM\s+(?:DE|A)\s+([^,;:]+)", re.IGNORECASE)
# Transferencias con ordenante/beneficiario
_TRANSFER_PARTY = re.compile(r"TRANSFERENCIA\s+(?:DE|A|DE:|A:)\s+([^,;:]+)", re.IGNORECASE)


def clean_description(raw: str) -> str:
    """Concepto limpio para mostrar y para matching de reglas."""
    text = _WHITESPACE.sub(" ", raw.strip())
    text = _PREFIXES.sub("", text)
    return text.strip()


def concept_of(raw: str) -> str:
    """El concepto de un movimiento: limpio y en mayúsculas. Es la clave de la pista y de
    las reglas exactas (§6.4): dos movimientos con el mismo concepto son el mismo comercio."""
    return clean_description(raw).upper()


def is_bizum(raw: str) -> bool:
    return "BIZUM" in raw.upper()


def extract_counterparty(raw: str) -> str | None:
    for pattern in (_BIZUM, _TRANSFER_PARTY):
        m = pattern.search(raw)
        if m:
            return _WHITESPACE.sub(" ", m.group(1).strip()).title()
    return None
