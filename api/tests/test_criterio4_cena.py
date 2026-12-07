"""Criterio 4 de la spec (§12), de punta a punta por la API.

Cena de 80 € dividida entre cuatro: Ana invitada, Juan y Lucía te deben, y tu parte.
Luego llegan sus dos Bizums. Los saldos quedan en 0, Comer fuera suma solo tu parte
más lo invitado, y los Bizums no cuentan como ingresos.
"""
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.domain import balances as b
from app.models import Category, PersonAlias
from tests import factories as f

NOV = (date(2026, 11, 1), date(2026, 11, 30))


def test_caso_cena(client, db):
    comer = db.scalar(select(Category).where(Category.name == "Comer fuera"))
    cena = f.tx(db, "-80.00", description="BAR LA ESQUINA MADRID", booked_at=date(2026, 11, 10))
    bizum_juan = f.tx(db, "20.00", description="BIZUM DE JUAN GARCIA, CONCEPTO cena", booked_at=date(2026, 11, 11))
    bizum_lucia = f.tx(db, "20.00", description="BIZUM DE LUCIA PEREZ", booked_at=date(2026, 11, 11))
    bizum_juan.counterparty, bizum_lucia.counterparty = "Juan Garcia", "Lucia Perez"
    db.flush()

    res = client.post(f"/transactions/{cena.id}/classify", json={
        "type": "expense", "category_id": str(comer.id), "allocations": [
            {"kind": "invited", "amount": "20.00", "person_name": "Ana"},
            {"kind": "owed", "amount": "20.00", "person_name": "Juan"},
            {"kind": "owed", "amount": "20.00", "person_name": "Lucía"},
        ],
    })
    assert res.status_code == 200, res.text
    ids = {p["name"]: p["id"] for p in res.json()["persons_created"]}
    saldos = {p["name"]: p["balance"] for p in client.get("/persons").json()}
    assert saldos == {"Ana": "0.00", "Juan": "20.00", "Lucía": "20.00"}

    for tx, name in ((bizum_juan, "Juan"), (bizum_lucia, "Lucía")):
        res = client.post(f"/transactions/{tx.id}/classify", json={
            "type": "income", "allocations": [{"kind": "person_payment", "amount": "20.00", "person_id": ids[name]}],
        })
        assert res.status_code == 200, res.text

    assert {p["name"]: p["balance"] for p in client.get("/persons").json()} == {"Ana": "0.00", "Juan": "0.00", "Lucía": "0.00"}
    assert b.spending_by_category(db, *NOV) == {comer.id: Decimal("40.00")}
    assert b.income_total(db, *NOV) == Decimal("0")
    learned = {a.alias for a in db.scalars(select(PersonAlias))}
    assert learned == {"Juan Garcia", "Lucia Perez"}
