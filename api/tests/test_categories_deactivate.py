"""Desactivar una categoría eligiendo destino (§6.1, paso 6b-2).

Es una operación en bloque: cada movimiento cambia con su evento, las reglas pasan al destino y
cada apunte de persona se compensa con dos entradas con su fecha original. El saldo y el Inicio
no cambian.
"""
from datetime import date

import pytest
from sqlalchemy import func, select

from app.domain import balances, clock
from app.models import AllocationKind as K
from app.models import BulkChange, Category, ClassificationEvent, PersonEntry, PersonEntryKind, Rule
from tests import factories as f


@pytest.fixture(autouse=True)
def hoy(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: date(2026, 11, 13))


def cat(db, name):
    return db.scalar(select(Category).where(Category.name == name))


def deactivate(client, c, target=None):
    return client.post(f"/categories/{c.id}/deactivate", json={"target_id": str(target.id)} if target else {})


@pytest.fixture
def subs(db):
    """Suscripciones en uso: 3 gastos (uno dividido con Ana, uno excepcional), una devolución,
    2 reglas y dos apuntes de Ana (Pagó por mí y Perdonar deuda), en octubre y noviembre."""
    ana = f.person(db, "Ana")
    f.classified_tx(db, "-9.99", "Suscripciones", booked_at=date(2026, 10, 3))
    f.classified_tx(db, "-10.00", "Suscripciones", allocations=[(K.mine, "-6.00", None), (K.owed, "-4.00", ana)],
                    booked_at=date(2026, 11, 2))
    f.classified_tx(db, "-120.00", "Suscripciones", is_exceptional=True, booked_at=date(2026, 11, 5))
    f.classified_tx(db, "3.00", "Suscripciones", is_refund=True, booked_at=date(2026, 11, 6))
    for value in ("NETFLIX.COM", "SPOTIFY"):
        db.add(Rule(priority=10, matcher={"field": "normalized", "op": "iexact", "value": value},
                    category_id=cat(db, "Suscripciones").id))
    f.person_entry(db, ana, PersonEntryKind.paid_for_me, "-15.00", "Suscripciones", day=date(2026, 10, 20))
    f.person_entry(db, ana, PersonEntryKind.forgiven, "-2.00", "Suscripciones", day=date(2026, 11, 8))
    db.flush()
    return ana


def figures(client, period, day=None):
    body = client.get("/home", params={"period": period, **({"day": day} if day else {})}).json()
    return body["summary"]


def test_desactivar_mueve_todo_y_nada_cambia_en_las_cifras(client, db, subs):
    before = {p: figures(client, *p) for p in [("total",), ("month", "2026-10-15"), ("month", "2026-11-10")]}
    saldo = balances.balance(db, subs.id)
    old, ocio = cat(db, "Suscripciones"), cat(db, "Ocio")

    res = deactivate(client, old, ocio)
    assert res.status_code == 200, res.text
    assert {k: res.json()[k] for k in ("movements", "rules", "entries")} == {"movements": 4, "rules": 2, "entries": 2}

    bulk = db.get(BulkChange, res.json()["bulk_id"])
    assert (bulk.kind, bulk.category_id, bulk.target_category_id, len(bulk.rule_ids)) == ("deactivate", old.id, ocio.id, 2)
    assert not old.active
    events = db.scalars(select(ClassificationEvent).where(ClassificationEvent.bulk_id == bulk.id)).all()
    assert len(events) == 4 and {e.actor for e in events} == {"user"}
    assert {e.after["category_id"] for e in events} == {str(ocio.id)}
    assert all(e.before["category_id"] == str(old.id) for e in events)
    # División, excepcional y devolución se quedan
    by_amount = {e.after["allocations"][0]["amount"] if len(e.after["allocations"]) == 1 else "split": e for e in events}
    assert by_amount["-120.00"].after["is_exceptional"] and by_amount["3.00"].after["is_refund"]
    assert len(by_amount["split"].after["allocations"]) == 2
    assert {r.category_id for r in db.scalars(select(Rule))} == {ocio.id}

    entries = db.scalars(select(PersonEntry).where(PersonEntry.bulk_id == bulk.id)).all()
    assert len(entries) == 4
    assert sorted((e.date, e.category_id == ocio.id, str(e.amount)) for e in entries) == [
        (date(2026, 10, 20), False, "15.00"), (date(2026, 10, 20), True, "-15.00"),
        (date(2026, 11, 8), False, "2.00"), (date(2026, 11, 8), True, "-2.00"),
    ]
    assert balances.balance(db, subs.id) == saldo

    for p, was in before.items():
        now = figures(client, *p)
        assert {k: now[k] for k in ("normal", "exceptional", "income", "saving")} == \
               {k: was[k] for k in ("normal", "exceptional", "income", "saving")}, p
        names = [c["name"] for c in now["categories"]]
        assert "Suscripciones" not in names
    total_before = {c["name"]: c["total"] for c in before[("total",)]["categories"]}
    total_now = {c["name"]: c["total"] for c in figures(client, "total")["categories"]}
    assert total_now["Ocio"] == total_before["Suscripciones"]


def test_sin_uso_se_desactiva_sin_destino(client, db):
    regalos = cat(db, "Regalos")
    res = deactivate(client, regalos)
    assert res.status_code == 200, res.text
    assert not regalos.active
    assert db.get(BulkChange, res.json()["bulk_id"]).kind == "deactivate"


def test_en_uso_sin_destino_422(client, db, subs):
    res = deactivate(client, cat(db, "Suscripciones"))
    assert (res.status_code, res.json()["detail"]) == (422, "Elige a dónde pasa lo suyo")


def test_destino_que_no_vale(client, db, subs):
    old = cat(db, "Suscripciones")
    for target in (old, cat(db, "Nómina")):
        res = deactivate(client, old, target)
        assert (res.status_code, res.json()["detail"]) == (422, "Elige otra categoría de gasto"), target.name
    cat(db, "Salud").active = False
    db.flush()
    assert deactivate(client, old, cat(db, "Salud")).json()["detail"] == "Elige otra categoría de gasto"


def test_otros_no_se_desactiva(client, db):
    cat(db, "Otros").name = "Varios"
    db.flush()
    res = deactivate(client, cat(db, "Varios"), cat(db, "Ocio"))
    assert (res.status_code, res.json()["detail"]) == (
        422, "Otros no se puede desactivar: ahí van Perdonar deuda y Me invita cuando su categoría no está")


def test_la_ultima_de_ingreso_no_se_desactiva(client, db):
    assert deactivate(client, cat(db, "Alquiler")).status_code == 200
    assert deactivate(client, cat(db, "Otros ingresos")).status_code == 200
    res = deactivate(client, cat(db, "Nómina"))
    assert (res.status_code, res.json()["detail"]) == (422, "Necesitas al menos una categoría de ingreso activa")


def test_doble_toque_da_409_y_un_solo_bulk(client, db, subs):
    old, ocio = cat(db, "Suscripciones"), cat(db, "Ocio")
    assert deactivate(client, old, ocio).status_code == 200
    res = deactivate(client, old, ocio)
    assert (res.status_code, res.json()["detail"]) == (409, "Esa categoría ya está desactivada")
    assert db.scalar(select(func.count()).select_from(BulkChange)) == 1


def test_bloquea_origen_y_destino_en_orden_de_id(client, db, subs):
    """X→Y e Y→X a la vez desde dos dispositivos: la segunda espera a la primera y ve su destino desactivado.
    Para eso desactivar bloquea las dos filas, siempre en el mismo orden (por id), antes de validar."""
    from sqlalchemy import event

    old, ocio = cat(db, "Suscripciones"), cat(db, "Ocio")
    locks = []

    def capture(conn, cursor, statement, params, context, executemany):
        if "FOR UPDATE" in statement and "categories" in statement:
            locks.append(params)

    conn = db.connection()
    event.listen(conn, "before_cursor_execute", capture)
    try:
        assert deactivate(client, old, ocio).status_code == 200
    finally:
        event.remove(conn, "before_cursor_execute", capture)
    assert len(locks) == 1
    ids = [v for v in (locks[0].values() if isinstance(locks[0], dict) else locks[0]) if not isinstance(v, int)]
    flat = [x for v in ids for x in (v if isinstance(v, (list, tuple)) else [v])]
    assert sorted(map(str, flat)) == sorted([str(old.id), str(ocio.id)])


def test_el_destino_se_mira_ya_bloqueado(client, db, subs):
    """Si el destino se desactivó mientras tanto (aquí, en la base, sin pasar por el objeto), no vale."""
    from sqlalchemy import text

    old, ocio = cat(db, "Suscripciones"), cat(db, "Ocio")
    db.execute(text("UPDATE categories SET active = false WHERE id = :id"), {"id": ocio.id})
    res = deactivate(client, old, ocio)
    assert (res.status_code, res.json()["detail"]) == (422, "Elige otra categoría de gasto")


def test_renombrar_y_desactivar_en_una_sola_peticion(client, db, subs):
    old, ocio = cat(db, "Suscripciones"), cat(db, "Ocio")
    res = client.post(f"/categories/{old.id}/deactivate",
                      json={"target_id": str(ocio.id), "name": "Subs", "color": "rojo", "icon": "mando"})
    assert res.status_code == 200, res.text
    assert (old.name, old.color, old.icon, old.active) == ("Subs", "rojo", "mando", False)


def test_si_algo_no_vale_no_se_guarda_nada(client, db, subs):
    old, ocio = cat(db, "Suscripciones"), cat(db, "Ocio")
    for body, msg in [
        ({"target_id": str(ocio.id), "name": "Ocio"}, "Ya tienes una categoría «Ocio»"),
        ({"target_id": str(ocio.id), "color": "fucsia"}, "Ese color no existe"),
        ({"name": "Subs"}, "Elige a dónde pasa lo suyo"),
    ]:
        res = client.post(f"/categories/{old.id}/deactivate", json=body)
        assert (res.status_code, res.json()["detail"]) == (422, msg), body
        assert (old.name, old.color, old.active) == ("Suscripciones", "violeta", True), body


def test_una_entrada_ya_anulada_no_se_compensa(client, db):
    ana = f.person(db, "Ana")
    e = f.person_entry(db, ana, PersonEntryKind.paid_for_me, "-15.00", "Salud")
    db.add(PersonEntry(person_id=ana.id, kind=e.kind, amount=-e.amount, category_id=e.category_id, date=e.date,
                       reverts_entry_id=e.id))
    db.flush()
    res = deactivate(client, cat(db, "Salud"))
    assert res.status_code == 200, res.text
    assert res.json()["entries"] == 0
