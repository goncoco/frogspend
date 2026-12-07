"""La fecha de hoy en Madrid, para las acciones de la ficha (§7.3).

Quien la use importa el módulo y llama a `clock.today()`, para que los tests puedan
parchearla. El contenedor corre en UTC: a las 00:30 en Madrid ya es el día siguiente.
"""
from datetime import date, datetime
from zoneinfo import ZoneInfo

_MADRID = ZoneInfo("Europe/Madrid")


def today() -> date:
    return datetime.now(_MADRID).date()
