"""Paso 6b-2: la API manda el color y el icono de cada categoría junto a su nombre.

El frontend pinta con eso y nunca con el nombre, así que renombrar no cambia nada de cómo se ve.
"""
from datetime import date

import pytest
from sqlalchemy import select

from app.domain import clock
from app.models import AllocationKind as K
from app.models import Category, Rule, TxStatus
from tests import factories as f

SUPER = {"color": "verde", "icon": "super"}


@pytest.fixture(autouse=True)
def hoy(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: date(2026, 11, 13))


def cat(db, name):
    return db.scalar(select(Category).where(Category.name == name))


@pytest.fixture
def renombrada(db):
    """Super con nombre nuevo, un gasto clasificado en ella y una regla."""
    super_ = cat(db, "Super")
    t = f.classified_tx(db, "-30.00", "Super", booked_at=date(2026, 11, 10))
    t.description_raw = "MERCADONA"
    db.add(Rule(priority=10, matcher={"field": "normalized", "op": "iexact", "value": "MERCADONA"}, category_id=super_.id))
    super_.name = "Supermercado"
    db.flush()
    return t


def test_categories_manda_clave_color_e_icono(client, db, renombrada):
    row = next(c for c in client.get("/categories").json() if c["name"] == "Supermercado")
    assert (row["key"], row["color"], row["icon"]) == ("super", "verde", "super")


def test_inicio_manda_color_e_icono(client, db, renombrada):
    [row] = client.get("/home", params={"period": "total"}).json()["summary"]["categories"]
    assert (row["name"], row["color"], row["icon"]) == ("Supermercado", "verde", "super")


def test_inicio_manda_el_id_para_abrir_el_historial(client, db, renombrada):
    """Tocar una barra abre el Historial filtrado por esa categoría: por su id, nunca por el nombre."""
    [row] = client.get("/home", params={"period": "total"}).json()["summary"]["categories"]
    assert row["id"] == str(cat(db, "Supermercado").id)


def test_historial_y_ficha_mandan_el_aspecto(client, db, renombrada):
    [item] = client.get("/history", params={"period": "all"}).json()["items"]
    assert item["state"]["category_look"] == SUPER
    detail = client.get(f"/transactions/{renombrada.id}/detail").json()
    assert detail["tx"]["state"]["category_look"] == SUPER


def test_reglas_y_conceptos_mandan_el_aspecto(client, db, renombrada):
    [rule] = client.get("/rules").json()
    assert rule["category_look"] == SUPER
    [concept] = client.get("/rules/concepts", params={"q": "mercadona"}).json()
    assert concept["last_category_look"] == SUPER


def test_ficha_de_persona_manda_el_aspecto(client, db):
    ana = f.person(db, "Ana")
    t = f.tx(db, "-20.00", allocations=[(K.owed, "-20.00", ana)])
    t.status, t.category_id = TxStatus.classified, cat(db, "Ocio").id
    db.flush()
    [item] = client.get(f"/persons/{ana.id}").json()["timeline"]
    assert item["category_look"] == {"color": "rosa", "icon": "ocio"}
    res = client.post(f"/persons/{ana.id}/entries", json={"kind": "forgiven", "amount": "5.00"})
    assert res.json()["category_look"] == {"color": "rosa", "icon": "ocio"}


def test_otros_se_encuentra_por_su_clave(client, db):
    """Con Otros renombrado, Perdonar deuda sin gasto previo sigue cayendo ahí."""
    cat(db, "Otros").name = "Varios"
    db.flush()
    juan = f.person(db, "Juan")
    client.post(f"/persons/{juan.id}/entries", json={"kind": "adjustment", "target": "10.00"})
    res = client.post(f"/persons/{juan.id}/entries", json={"kind": "forgiven", "amount": "10.00"})
    assert res.status_code == 200, res.text
    assert (res.json()["category"], res.json()["category_look"]) == ("Varios", {"color": "gris", "icon": "otros"})
