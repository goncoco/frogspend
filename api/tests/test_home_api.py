"""GET /home (§8): rango del periodo, comparación, cifras y serie mensual."""
from datetime import date

import pytest

from app.domain import clock
from app.models import PersonEntryKind as E
from tests import factories as f


@pytest.fixture(autouse=True)
def hoy(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: date(2026, 11, 13))


def test_home_mes_en_curso(client, db):
    f.classified_tx(db, "-10.00", "Super", booked_at=date(2026, 10, 13))
    f.classified_tx(db, "-20.00", "Super", booked_at=date(2026, 10, 20))
    f.classified_tx(db, "-5.00", "Super", booked_at=date(2026, 11, 10))
    res = client.get("/home", params={"period": "month"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["from"], body["to"], body["is_current"]) == ("2026-11-01", "2026-11-30", True)
    assert body["first_day"] == "2026-10-13"
    assert body["summary"]["normal"] == "5.00"
    assert body["summary"]["saving"] == "-5.00"
    assert (body["compare"]["from"], body["compare"]["to"]) == ("2026-10-01", "2026-10-13")
    assert body["compare"]["normal"] == "10.00"
    assert body["compare"]["pending_count"] == 0
    assert body["months"] is None


def test_home_sin_comparacion_si_el_periodo_anterior_es_previo_a_los_datos(client, db):
    # El primer dato es del 2 de noviembre: comparar con el 1–13 de octubre sería comparar con ceros
    f.classified_tx(db, "-5.00", "Super", booked_at=date(2026, 11, 2))
    assert client.get("/home", params={"period": "month"}).json()["compare"] is None
    # Con datos en octubre, sí hay comparación
    f.classified_tx(db, "-9.00", "Super", booked_at=date(2026, 10, 5))
    assert client.get("/home", params={"period": "month"}).json()["compare"] is not None


def test_home_base_vacia(client):
    body = client.get("/home", params={"period": "total"}).json()
    assert (body["from"], body["to"], body["first_day"]) == ("2026-11-13", "2026-11-13", "2026-11-13")
    s = body["summary"]
    assert (s["normal"], s["exceptional"], s["spending"], s["income"], s["saving"]) == ("0.00",) * 5
    assert s["pending"] == {"count": 0, "out": "0.00", "in": "0.00"}
    assert s["categories"] == []
    assert body["compare"] is None
    assert [m["month"] for m in body["months"]] == ["2026-11"]


def test_home_dia_futuro_es_hoy(client):
    body = client.get("/home", params={"period": "month", "day": "2027-01-01"}).json()
    assert (body["from"], body["to"]) == ("2026-11-01", "2026-11-30")


def test_home_anio_meses(client, db):
    f.classified_tx(db, "-480.00", "Coche", is_exceptional=True, booked_at=date(2026, 3, 9))
    f.tx(db, "-7.00", booked_at=date(2026, 11, 3))
    body = client.get("/home", params={"period": "year"}).json()
    months = body["months"]
    assert [m["month"] for m in months] == [f"2026-{m:02d}" for m in range(1, 12)]
    assert months[2] == {"month": "2026-03", "normal": "0.00", "exceptional": "480.00", "saving": "-480.00", "pending_count": 0}
    assert months[10]["pending_count"] == 1
    assert body["summary"]["pending"] == {"count": 1, "out": "7.00", "in": "0.00"}


def test_home_categorias_ordenadas_y_sin_ceros(client, db):
    p = f.person(db)
    f.classified_tx(db, "-10.00", "Super")
    f.classified_tx(db, "-40.00", "Coche", is_exceptional=True)
    f.classified_tx(db, "-5.00", "Coche")
    f.classified_tx(db, "24.00", "Compras", is_refund=True)
    f.person_entry(db, p, E.paid_for_me, "-15.00", "Ocio")
    f.person_entry(db, p, E.paid_for_me, "15.00", "Ocio")
    cats = client.get("/home", params={"period": "month"}).json()["summary"]["categories"]
    assert [c.pop("id") for c in cats] == [str(f.category(db, n).id) for n in ("Coche", "Super", "Compras")]
    assert cats == [
        {"name": "Coche", "color": "indigo", "icon": "coche", "normal": "5.00", "exceptional": "40.00", "total": "45.00"},
        {"name": "Super", "color": "verde", "icon": "super", "normal": "10.00", "exceptional": "0.00", "total": "10.00"},
        {"name": "Compras", "color": "ocre", "icon": "compras", "normal": "-24.00", "exceptional": "0.00", "total": "-24.00"},
    ]


def test_home_periodo_invalido(client):
    assert client.get("/home", params={"period": "quarter"}).status_code == 422


def test_criterio5_por_la_api(client, db):
    viajes = str(f.category(db, "Viajes").id)
    hotel = f.tx(db, "-300.00", booked_at=date(2026, 10, 8))
    vuelos = f.tx(db, "-180.00", booked_at=date(2026, 10, 8))
    bizum = f.tx(db, "200.00", booked_at=date(2026, 10, 15))
    for t in (hotel, vuelos):
        assert client.post(f"/transactions/{t.id}/classify", json={"type": "expense", "category_id": viajes}).status_code == 200
    res = client.post(f"/transactions/{bizum.id}/classify", json={"type": "income", "category_id": viajes, "is_refund": True})
    assert res.status_code == 200, res.text
    body = client.get("/home", params={"period": "month", "day": "2026-10-20"}).json()
    viajes_row = next(c for c in body["summary"]["categories"] if c["name"] == "Viajes")
    assert viajes_row["total"] == "280.00"
    assert body["summary"]["income"] == "0.00"
