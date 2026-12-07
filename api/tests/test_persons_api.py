"""API de personas: lista con saldo, alta, apodo, nombres del banco y ficha (§7.3)."""
from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.domain import clock
from app.models import AllocationKind as K
from app.models import Category, PersonAlias, PersonEntry, PersonEntryKind, TxStatus
from tests import factories as f


def cat(db, name):
    return db.scalar(select(Category).where(Category.name == name))


def classified(db, amount, category, allocations, booked_at=date(2026, 11, 10), description="BAR LA ESQUINA"):
    t = f.tx(db, amount, allocations=allocations, booked_at=booked_at, description=description)
    t.status = TxStatus.classified
    t.category_id = cat(db, category).id if category else None
    db.flush()
    return t


def test_lista_con_saldos_y_en_paz(client, db):
    juan, ana = f.person(db, "Juan"), f.person(db, "Ana")
    classified(db, "-80.00", "Comer fuera", [(K.mine, "-50.00", None), (K.owed, "-30.00", juan)])
    out = {p["name"]: p for p in client.get("/persons").json()}
    assert out["Juan"]["balance"] == "30.00"
    assert out["Juan"]["last"] == {"label": "BAR LA ESQUINA", "date": "2026-11-10"}
    assert out["Ana"]["balance"] == "0.00"
    assert out["Ana"]["last"] is None
    assert out["Ana"]["aliases"] == []


def test_lista_trae_nombres_del_banco(client, db):
    pollo = f.person(db, "Pollo")
    db.add(PersonAlias(person_id=pollo.id, alias="Miguel Ángel Blanco", alias_norm="miguel angel blanco"))
    db.flush()
    out = {p["name"]: p for p in client.get("/persons").json()}
    assert out["Pollo"]["aliases"] == ["Miguel Ángel Blanco"]


def test_alta_con_nombre_del_banco(client, db):
    res = client.post("/persons", json={"name": " Pablo ", "alias": "Pablo Gil Sanz"})
    assert res.status_code == 201, res.text
    assert res.json()["name"] == "Pablo"
    alias = db.scalar(select(PersonAlias).where(PersonAlias.alias == "Pablo Gil Sanz"))
    assert alias.alias_norm == "pablo gil sanz"


def test_alta_repetida_422(client, db):
    f.person(db, "Juan")
    res = client.post("/persons", json={"name": "juan"})
    assert res.status_code == 422
    assert res.json()["detail"] == "Ya hay una persona que se llama juan"


def test_alta_sin_nombre_422(client):
    res = client.post("/persons", json={"name": "  "})
    assert res.status_code == 422
    assert res.json()["detail"] == "Falta el apodo"


def test_renombrar(client, db):
    p = f.person(db, "Juan")
    res = client.patch(f"/persons/{p.id}", json={"name": "Juanito"})
    assert res.json() == {"id": str(p.id), "name": "Juanito"}


def test_renombrar_a_otra_existente_422(client, db):
    p = f.person(db, "Juan")
    f.person(db, "Ana")
    res = client.patch(f"/persons/{p.id}", json={"name": "ANA"})
    assert res.status_code == 422


def test_alias_de_otra_422(client, db):
    juan, ana = f.person(db, "Juan"), f.person(db, "Ana")
    assert client.post(f"/persons/{juan.id}/aliases", json={"alias": "Juan García"}).status_code == 201
    res = client.post(f"/persons/{ana.id}/aliases", json={"alias": "JUAN GARCIA"})
    assert res.status_code == 422
    assert res.json()["detail"] == "«JUAN GARCIA» ya es el nombre en el banco de Juan"


def test_quitar_alias(client, db):
    juan = f.person(db, "Juan")
    alias_id = client.post(f"/persons/{juan.id}/aliases", json={"alias": "Juan García"}).json()["id"]
    assert client.delete(f"/persons/{juan.id}/aliases/{alias_id}").status_code == 204
    assert db.scalar(select(PersonAlias).where(PersonAlias.person_id == juan.id)) is None


def test_ficha_invitado_mes_ano_total(client, db, monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: date(2026, 11, 13))
    ana = f.person(db, "Ana")
    classified(db, "-40.00", "Ocio", [(K.mine, "-20.00", None), (K.invited, "-20.00", ana)], booked_at=date(2026, 11, 2))
    classified(db, "-30.00", "Ocio", [(K.mine, "-20.00", None), (K.invited, "-10.00", ana)], booked_at=date(2026, 3, 2))
    classified(db, "-10.00", "Ocio", [(K.mine, "-5.00", None), (K.invited, "-5.00", ana)], booked_at=date(2025, 12, 2))
    out = client.get(f"/persons/{ana.id}").json()
    assert out["invited"] == {"month": "20.00", "year": "30.00", "total": "35.00"}
    assert [(i["kind"], i["amount"], i["date"]) for i in out["timeline"]] == [
        ("invited", "20.00", "2026-11-02"), ("invited", "10.00", "2026-03-02"), ("invited", "5.00", "2025-12-02"),
    ]


def test_ficha_saldo_alias_y_entradas(client, db):
    juan = f.person(db, "Juan")
    db.add(PersonAlias(person_id=juan.id, alias="Juan García", alias_norm="juan garcia"))
    classified(db, "-80.00", "Comer fuera", [(K.mine, "-50.00", None), (K.owed, "-30.00", juan)])
    db.add(PersonEntry(person_id=juan.id, kind=PersonEntryKind.adjustment, amount=Decimal("-30.00"),
                       date=date(2026, 11, 12), note="en efectivo"))
    db.flush()
    out = client.get(f"/persons/{juan.id}").json()
    assert out["balance"] == "0.00"
    assert [a["alias"] for a in out["aliases"]] == ["Juan García"]
    assert [(i["kind"], i["label"], i["amount"]) for i in out["timeline"]] == [
        ("adjustment", "en efectivo", "-30.00"), ("owed", "BAR LA ESQUINA", "30.00"),
    ]


def test_ficha_sin_anuladas(client, db):
    juan = f.person(db, "Juan")
    e = PersonEntry(person_id=juan.id, kind=PersonEntryKind.adjustment, amount=Decimal("-30.00"), date=date(2026, 11, 12))
    db.add(e)
    db.flush()
    db.add(PersonEntry(person_id=juan.id, kind=e.kind, amount=Decimal("30.00"), date=e.date, reverts_entry_id=e.id))
    db.flush()
    assert client.get(f"/persons/{juan.id}").json()["timeline"] == []


def test_ficha_inexistente_404(client):
    assert client.get("/persons/00000000-0000-0000-0000-000000000000").status_code == 404


def test_sin_token_401(client):
    from app.main import app

    assert TestClient(app).get("/persons").status_code == 401
