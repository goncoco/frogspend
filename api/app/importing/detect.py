"""Selección de parser por detección de formato, no por extensión (§7)."""
from app.importing import imagin, revolut
from app.importing.base import ParserError

# (source, account_name, módulo). Cada sniff valida su cabecera exacta.
PARSERS = [
    ("csv_revolut", "revolut", revolut),
    ("csv_imagin", "imagin", imagin),
]


def detect(content: bytes) -> tuple[str, str, object]:
    head = content[:4096]
    for source, account_name, module in PARSERS:
        if module.sniff(head):
            return source, account_name, module
    if head[:2] == b"PK" or head[:4] == b"\xd0\xcf\x11\xe0":
        raise ParserError(
            "Fichero Excel recibido: el export soportado de imagin es el CSV (extractDocument). "
            "Si solo puedes exportar Excel, avisa para escribir ese parser."
        )
    raise ParserError(
        "Formato de fichero no reconocido: ni CSV de Revolut (EN/es-es) ni CSV de imagin. No se importa nada."
    )
