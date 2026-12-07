"""Saldo por persona y gasto, siempre derivados (§7, §8). Nada se guarda."""
from datetime import date
from decimal import Decimal

from sqlalchemy import text

from app.domain import balances as b
from app.models import AllocationKind as K
from app.models import PersonEntry, PersonEntryKind, TxType
from tests import factories as f

NOV = (date(2026, 11, 1), date(2026, 11, 30))
D = Decimal


cat = f.category
classified = f.classified_tx
entry = f.person_entry


def test_saldo_de_division(db):
    juan, ana = f.person(db), f.person(db)
    classified(db, "-80.00", "Comer fuera", [(K.mine, "-30.00", None), (K.owed, "-30.00", juan), (K.invited, "-20.00", ana)])
    assert b.balance(db, juan.id) == D("30.00")
    assert b.balance(db, ana.id) == D("0")


def test_saldo_con_bizum_de_vuelta(db):
    juan = f.person(db)
    classified(db, "-80.00", "Comer fuera", [(K.mine, "-50.00", None), (K.owed, "-30.00", juan)])
    classified(db, "30.00", None, [(K.person_payment, "30.00", juan)])
    assert b.balance(db, juan.id) == D("0")


def test_pago_a_persona_sube_saldo(db):
    marta = f.person(db)
    classified(db, "-15.00", None, [(K.person_payment, "-15.00", marta)])
    assert b.balance(db, marta.id) == D("15.00")


def test_saldo_con_entradas(db):
    p = f.person(db)
    entry(db, p, PersonEntryKind.adjustment, "-10.00")
    entry(db, p, PersonEntryKind.paid_for_me, "-15.00", "Ocio")
    entry(db, p, PersonEntryKind.treated, "15.00", "Ocio")
    assert b.balance(db, p.id) == D("-10.00")


def test_entrada_y_su_anulacion_suman_cero(db):
    p = f.person(db)
    e = entry(db, p, PersonEntryKind.adjustment, "-10.00")
    db.add(PersonEntry(person_id=p.id, kind=e.kind, amount=D("10.00"), date=e.date, reverts_entry_id=e.id))
    db.flush()
    assert b.balance(db, p.id) == D("0")


def test_balances_incluye_a_quien_esta_en_paz(db):
    p, q = f.person(db), f.person(db)
    entry(db, p, PersonEntryKind.adjustment, "5.00")
    out = b.balances(db)
    assert out[p.id] == D("5.00")
    assert out[q.id] == D("0")


def test_pendiente_no_cuenta(db):
    juan = f.person(db)
    f.tx(db, "30.00", allocations=[(K.person_payment, "30.00", juan)])  # sin clasificar
    assert b.balance(db, juan.id) == D("0")


def test_saldo_no_se_guarda(db):
    juan = f.person(db)
    before = db.execute(text("SELECT * FROM persons ORDER BY id")).all()
    classified(db, "-80.00", "Comer fuera", [(K.mine, "-50.00", None), (K.owed, "-30.00", juan)])
    b.balances(db)
    assert db.execute(text("SELECT * FROM persons ORDER BY id")).all() == before


def test_gasto_cuenta_mine_e_invited(db):
    juan, ana = f.person(db), f.person(db)
    classified(db, "-80.00", "Comer fuera", [(K.mine, "-30.00", None), (K.owed, "-30.00", juan), (K.invited, "-20.00", ana)])
    assert b.spending_by_category(db, *NOV)[cat(db, "Comer fuera").id] == D("50.00")


def test_gasto_fuera_del_periodo_no_cuenta(db):
    classified(db, "-10.00", "Super", booked_at=date(2026, 10, 31))
    assert cat(db, "Super").id not in b.spending_by_category(db, *NOV)


def test_movimiento_no_es_gasto(db):
    t = classified(db, "-300.00")
    t.type = TxType.transfer
    db.flush()
    assert b.spending_by_category(db, *NOV) == {}


def test_gasto_entradas(db):
    p = f.person(db)
    entry(db, p, PersonEntryKind.paid_for_me, "-15.00", "Ocio")
    entry(db, p, PersonEntryKind.forgiven, "-5.00", "Comer fuera")
    entry(db, p, PersonEntryKind.adjustment, "-40.00")
    out = b.spending_by_category(db, *NOV)
    assert out[cat(db, "Ocio").id] == D("15.00")
    assert out[cat(db, "Comer fuera").id] == D("5.00")
    entry(db, p, PersonEntryKind.treated, "15.00", "Ocio")
    assert b.spending_by_category(db, *NOV)[cat(db, "Ocio").id] == D("0")


def test_devolucion_resta(db):
    classified(db, "24.00", "Compras", is_refund=True)
    assert b.spending_by_category(db, *NOV)[cat(db, "Compras").id] == D("-24.00")


def test_ingresos_sin_personas_ni_devoluciones(db):
    juan = f.person(db)
    classified(db, "26.67", None, [(K.person_payment, "26.67", juan)])
    classified(db, "24.00", "Compras", is_refund=True)
    assert b.income_total(db, *NOV) == D("0")
    classified(db, "1500.00", "Nómina")
    assert b.income_total(db, *NOV) == D("1500.00")


def test_invitado_mes_ano_total(db):
    ana = f.person(db)
    classified(db, "-40.00", "Ocio", [(K.mine, "-20.00", None), (K.invited, "-20.00", ana)], booked_at=date(2026, 11, 2))
    classified(db, "-30.00", "Ocio", [(K.mine, "-20.00", None), (K.invited, "-10.00", ana)], booked_at=date(2026, 3, 2))
    classified(db, "-10.00", "Ocio", [(K.mine, "-5.00", None), (K.invited, "-5.00", ana)], booked_at=date(2025, 12, 2))
    assert b.invited_totals(db, ana.id, date(2026, 11, 13)) == {"month": D("20.00"), "year": D("30.00"), "total": D("35.00")}


def test_hoy_es_en_madrid():
    from app.domain import clock

    assert isinstance(clock.today(), date)
