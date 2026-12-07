"""Criterio 7 de la spec (§12): las cifras del Inicio de un mes coinciden con una consulta
SQL de comprobación escrita a mano (`app/sql/comprobar_mes.sql`, la misma que usa
`bin/comprobar-mes` en producción). También se comparan con cifras esperadas escritas aquí,
para que la consulta y la API no puedan equivocarse a la vez de la misma manera.
"""
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import text

from app.domain import clock
from app.models import AllocationKind as K
from app.models import PersonEntryKind as E
from app.models import TxType
from tests import factories as f

SQL = (Path(__file__).parent.parent / "app" / "sql" / "comprobar_mes.sql").read_text()


@pytest.fixture(autouse=True)
def hoy(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: date(2026, 11, 30))


def comprobar(db, desde: date, hasta: date) -> dict[str, Decimal]:
    # Variables de psql (:'desde') → parámetros enlazados
    sql = SQL.replace(":'desde'::date", "cast(:desde as date)").replace(":'hasta'::date", "cast(:hasta as date)")
    return {k: Decimal(v) for k, v in db.execute(text(sql), {"desde": desde, "hasta": hasta})}


def test_criterio7_cifras_coinciden_con_sql(client, db):
    juan, ana = f.person(db), f.person(db)
    # Cena de 90: tu parte 30, Juan te debe 30, a Ana la invitas (30) → 60 de gasto
    f.classified_tx(db, "-90.00", "Comer fuera", [(K.mine, "-30.00", None), (K.owed, "-30.00", juan), (K.invited, "-30.00", ana)])
    f.classified_tx(db, "-480.00", "Coche", is_exceptional=True)
    f.classified_tx(db, "-41.50", "Super")
    f.classified_tx(db, "24.00", "Compras", is_refund=True)
    f.classified_tx(db, "2150.00", "Nómina")
    f.classified_tx(db, "30.00", None, [(K.person_payment, "30.00", juan)])  # Juan te paga
    f.classified_tx(db, "-12.00", None, [(K.person_payment, "-12.00", ana)])  # le pagas a Ana
    traspaso = f.classified_tx(db, "-500.00")
    traspaso.type = TxType.transfer
    f.person_entry(db, ana, E.paid_for_me, "-15.00", "Ocio")
    f.person_entry(db, juan, E.forgiven, "-10.00", "Comer fuera")
    f.person_entry(db, ana, E.treated, "3.00", "Ocio")
    f.person_entry(db, juan, E.adjustment, "7.00")
    f.tx(db, "-19.99")  # pendiente
    f.classified_tx(db, "-1000.00", "Super", booked_at=date(2026, 10, 31))  # ruido
    f.classified_tx(db, "-1000.00", "Super", booked_at=date(2026, 12, 1))
    f.person_entry(db, ana, E.paid_for_me, "-1000.00", "Ocio", day=date(2026, 12, 1))
    db.flush()

    # 60 + 41,50 − 24 + 15 + 10 − 3 = 99,50 normal; 480 excepcional; 2150 ingresos
    esperado = {"gasto_normal": Decimal("99.50"), "excepcional": Decimal("480.00"), "ingresos": Decimal("2150.00"),
                "ahorro": Decimal("1570.50"), "pendientes": Decimal("1")}
    assert comprobar(db, date(2026, 11, 1), date(2026, 11, 30)) == esperado

    s = client.get("/home", params={"period": "month", "day": "2026-11-15"}).json()["summary"]
    api = {"gasto_normal": s["normal"], "excepcional": s["exceptional"], "ingresos": s["income"],
           "ahorro": s["saving"], "pendientes": s["pending"]["count"]}
    assert {k: Decimal(str(v)) for k, v in api.items()} == esperado
