"""Acciones de la ficha (§7.3): ajustar cuentas, pagó por mí, me invita y perdonar deuda."""
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.domain import balances as b
from app.domain import clock
from app.models import AllocationKind as K
from app.models import Category, PersonEntry, TxStatus
from tests import factories as f

D = Decimal
NOV = (date(2026, 11, 1), date(2026, 11, 30))


@pytest.fixture(autouse=True)
def hoy(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: date(2026, 11, 13))


def cat(db, name):
    return db.scalar(select(Category).where(Category.name == name))


def owes(db, person, amount, category="Comer fuera", booked_at=date(2026, 11, 10)):
    t = f.tx(db, f"-{amount}", allocations=[(K.owed, f"-{amount}", person)], booked_at=booked_at)
    t.status = TxStatus.classified
    t.category_id = cat(db, category).id
    db.flush()
    return t


def post(client, person, **body):
    return client.post(f"/persons/{person.id}/entries", json=body)


def test_ajustar_a_cero(client, db):
    juan = f.person(db)
    owes(db, juan, "30.00")
    res = post(client, juan, kind="adjustment", target="0", note="en efectivo")
    assert res.status_code == 200, res.text
    assert res.json()["balance"] == "0.00"
    e = db.scalar(select(PersonEntry).where(PersonEntry.person_id == juan.id))
    assert (e.amount, e.date, e.category_id) == (D("-30.00"), date(2026, 11, 13), None)


def test_ajustar_a_le_debes(client, db):
    juan = f.person(db)
    owes(db, juan, "30.00")
    assert post(client, juan, kind="adjustment", target="-5.00").json()["balance"] == "-5.00"


def test_ajustar_no_toca_el_gasto(client, db):
    juan = f.person(db)
    owes(db, juan, "30.00")
    post(client, juan, kind="adjustment", target="0")
    assert b.spending_by_category(db, *NOV) == {}


def test_ajustar_mismo_saldo_422(client, db):
    juan = f.person(db)
    res = post(client, juan, kind="adjustment", target="0")
    assert res.status_code == 422
    assert res.json()["detail"] == "El saldo ya está en eso"


def test_pago_por_mi_es_gasto(client, db):
    marta = f.person(db)
    res = post(client, marta, kind="paid_for_me", amount="15.00", category_id=str(cat(db, "Ocio").id))
    assert res.json() == {"entry_id": res.json()["entry_id"], "balance": "-15.00", "category": "Ocio",
                          "category_look": {"color": "rosa", "icon": "ocio"}}
    assert b.spending_by_category(db, *NOV)[cat(db, "Ocio").id] == D("15.00")


def test_pago_por_mi_sin_categoria_422(client, db):
    res = post(client, f.person(db), kind="paid_for_me", amount="15.00")
    assert res.status_code == 422
    assert res.json()["detail"] == "Falta la categoría"


def test_pago_por_mi_con_categoria_de_ingreso_422(client, db):
    res = post(client, f.person(db), kind="paid_for_me", amount="15.00", category_id=str(cat(db, "Nómina").id))
    assert res.status_code == 422
    assert res.json()["detail"] == "Hace falta una categoría de gasto"


def test_perdonar_va_a_categoria_del_ultimo_owed(client, db):
    juan = f.person(db, "Juan")
    owes(db, juan, "10.00", "Ocio", date(2026, 10, 1))
    owes(db, juan, "20.00", "Comer fuera", date(2026, 11, 5))
    res = post(client, juan, kind="forgiven", amount="5.00")
    assert res.json()["category"] == "Comer fuera"
    assert res.json()["balance"] == "25.00"
    assert b.spending_by_category(db, *NOV)[cat(db, "Comer fuera").id] == D("5.00")


def test_perdonar_sin_deuda_previa_va_a_otros(client, db):
    juan = f.person(db, "Juan")
    post(client, juan, kind="adjustment", target="10.00")
    assert post(client, juan, kind="forgiven", amount="10.00").json()["category"] == "Otros"


def test_perdonar_mas_de_lo_que_debe_422(client, db):
    juan = f.person(db, "Juan")
    owes(db, juan, "20.00")
    res = post(client, juan, kind="forgiven", amount="25.00")
    assert res.status_code == 422
    assert res.json()["detail"] == "Juan te debe 20,00 €: no puedes perdonar más"


def test_perdonar_categoria_desactivada_va_a_otros(client, db):
    juan = f.person(db, "Juan")
    owes(db, juan, "20.00", "Salud")
    cat(db, "Salud").active = False
    db.flush()
    assert post(client, juan, kind="forgiven", amount="20.00").json()["category"] == "Otros"


def test_me_invita_resta_del_gasto(client, db):
    marta = f.person(db, "Marta")
    post(client, marta, kind="paid_for_me", amount="15.00", category_id=str(cat(db, "Ocio").id))
    res = post(client, marta, kind="treated", amount="15.00")
    assert res.json()["category"] == "Ocio"
    assert res.json()["balance"] == "0.00"
    assert b.spending_by_category(db, *NOV)[cat(db, "Ocio").id] == D("0")


def test_me_invita_mas_422(client, db):
    marta = f.person(db, "Marta")
    post(client, marta, kind="paid_for_me", amount="15.00", category_id=str(cat(db, "Ocio").id))
    res = post(client, marta, kind="treated", amount="20.00")
    assert res.status_code == 422
    assert res.json()["detail"] == "Le debes 15,00 € a Marta: no te puede invitar a más"


def test_importe_cero_422(client, db):
    res = post(client, f.person(db), kind="paid_for_me", amount="0", category_id=str(cat(db, "Ocio").id))
    assert res.status_code == 422
    assert res.json()["detail"] == "Pon un importe"


def test_deshacer_entrada(client, db):
    juan = f.person(db)
    owes(db, juan, "30.00")
    entry_id = post(client, juan, kind="adjustment", target="0").json()["entry_id"]
    res = client.post(f"/person-entries/{entry_id}/undo")
    assert res.status_code == 200, res.text
    assert res.json()["balance"] == "30.00"
    rows = db.scalars(select(PersonEntry).where(PersonEntry.person_id == juan.id)).all()
    assert sorted(r.amount for r in rows) == [D("-30.00"), D("30.00")]
    assert client.get(f"/persons/{juan.id}").json()["timeline"][0]["kind"] == "owed"


def test_deshacer_dos_veces_409(client, db):
    juan = f.person(db)
    entry_id = post(client, juan, kind="adjustment", target="5.00").json()["entry_id"]
    undo_id = client.post(f"/person-entries/{entry_id}/undo").json()["entry_id"]
    for target in (entry_id, undo_id):
        res = client.post(f"/person-entries/{target}/undo")
        assert res.status_code == 409
        assert res.json()["detail"] == "Eso ya está deshecho"
    assert db.scalar(select(func.count()).select_from(PersonEntry)) == 2
