"""GET /history (§6.5): clasificados, filtros, estado con nombres y origen."""
from datetime import date

import pytest
from sqlalchemy import select

from app.domain import clock
from app.models import Category, Rule
from app.pipeline.run import apply_rules
from tests import factories as f


@pytest.fixture(autouse=True)
def hoy(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: date(2026, 11, 13))


def cat_id(db, name):
    return str(db.scalar(select(Category).where(Category.name == name)).id)


def classify(client, t, category=None, type_="expense", **body):
    res = client.post(f"/transactions/{t.id}/classify", json={"type": type_, "category_id": category, **body})
    assert res.status_code == 200, res.text
    return res.json()


def history(client, **params):
    res = client.get("/history", params=params)
    assert res.status_code == 200, res.text
    return res.json()


def ids(page):
    return [i["id"] for i in page["items"]]


def test_solo_clasificados_y_orden(client, db):
    f.tx(db, "-1.00", booked_at=date(2026, 11, 12))  # pendiente
    a = f.tx(db, "-2.00", booked_at=date(2026, 11, 1))
    b = f.tx(db, "-3.00", booked_at=date(2026, 11, 10))
    c = f.tx(db, "-4.00", booked_at=date(2026, 10, 5))
    for t in (a, b, c):
        classify(client, t, cat_id(db, "Super"))
    page = history(client)
    assert ids(page) == [str(b.id), str(a.id), str(c.id)]
    assert page["total"] == 3
    assert page["from"] is None and page["to"] is None and page["is_current"] is True


def test_periodo_mes(client, db):
    oct_ = f.tx(db, "-2.00", booked_at=date(2026, 10, 20))
    nov = f.tx(db, "-3.00", booked_at=date(2026, 11, 2))
    for t in (oct_, nov):
        classify(client, t, cat_id(db, "Super"))
    page = history(client, period="month", day="2026-10-15")
    assert (page["from"], page["to"]) == ("2026-10-01", "2026-10-31")
    assert page["is_current"] is False
    assert ids(page) == [str(oct_.id)]


def test_filtro_categoria_y_transfer(client, db):
    gasto = f.tx(db, "-10.00")
    devolucion = f.tx(db, "5.00")
    otro = f.tx(db, "-7.00")
    traspaso = f.tx(db, "-300.00")
    classify(client, gasto, cat_id(db, "Super"))
    classify(client, devolucion, cat_id(db, "Super"), type_="income", is_refund=True)
    classify(client, otro, cat_id(db, "Ocio"))
    classify(client, traspaso, None, type_="transfer")
    assert set(ids(history(client, category=cat_id(db, "Super")))) == {str(gasto.id), str(devolucion.id)}
    assert ids(history(client, category="transfer")) == [str(traspaso.id)]


def test_filtro_cuenta_y_persona(client, db):
    revolut = f.account(db, "revolut")
    ana = f.person(db, "Ana")
    en_revolut = f.tx(db, "-80.00", acc=revolut)
    bizum = f.tx(db, "20.00", description="BIZUM DE ANA")
    suelto = f.tx(db, "-5.00")
    classify(client, en_revolut, cat_id(db, "Comer fuera"),
             allocations=[{"kind": "owed", "amount": "20.00", "person_id": str(ana.id)}])
    classify(client, bizum, None, type_="income",
             allocations=[{"kind": "person_payment", "amount": "20.00", "person_id": str(ana.id)}])
    classify(client, suelto, cat_id(db, "Super"))
    assert ids(history(client, account="revolut")) == [str(en_revolut.id)]
    assert set(ids(history(client, person=str(ana.id)))) == {str(en_revolut.id), str(bizum.id)}


def test_origen_regla_y_deshacer(client, db):
    t = f.tx(db, "-12.00", description="MERCADONA AV DE LA PAZ")
    rule = Rule(priority=10, matcher={"field": "normalized", "op": "icontains", "value": "MERCADONA"},
                category_id=db.scalar(select(Category).where(Category.name == "Super")).id)
    db.add(rule)
    db.flush()
    assert apply_rules(db, [t]) == 1
    classify(client, t, cat_id(db, "Ocio"))
    assert ids(history(client, origin="user")) == [str(t.id)]
    assert client.post(f"/transactions/{t.id}/undo").status_code == 200
    page = history(client, origin=f"rule:{rule.id}")
    assert ids(page) == [str(t.id)]
    assert page["items"][0]["origin"] == {"actor": "rule", "rule_id": str(rule.id), "rule_value": "MERCADONA"}
    assert history(client, origin="user")["items"] == []


def test_busqueda_sin_acentos(client, db):
    t = f.tx(db, "-3.50", description="CAFÉ DEL SOL MADRID")
    classify(client, t, cat_id(db, "Comer fuera"))
    assert ids(history(client, q="cafe sol")) == [str(t.id)]
    assert ids(history(client, q="Sol  CAFE")) == [str(t.id)]
    assert history(client, q="cafe luna")["items"] == []


def test_estado_dividido(client, db):
    ana, juan = f.person(db, "Ana"), f.person(db, "Juan")
    t = f.tx(db, "-80.00")
    classify(client, t, cat_id(db, "Comer fuera"), allocations=[
        {"kind": "invited", "amount": "20.00", "person_id": str(ana.id)},
        {"kind": "owed", "amount": "20.00", "person_id": str(juan.id)},
    ])
    item = history(client)["items"][0]
    assert item["mine"] == "40.00"
    assert item["origin"] == {"actor": "user", "rule_id": None, "rule_value": None}
    state = item["state"]
    assert state["category"] == "Comer fuera" and state["status"] == "classified"
    assert sorted((p["name"], p["kind"], p["amount"]) for p in state["persons"]) == [
        ("Ana", "invited", "20.00"), ("Juan", "owed", "20.00")]


def test_paginacion(client, db):
    for day in (1, 2, 3):
        classify(client, f.tx(db, "-1.00", booked_at=date(2026, 11, day)), cat_id(db, "Super"))
    page = history(client, limit=2, offset=2)
    assert len(page["items"]) == 1
    assert page["total"] == 3
