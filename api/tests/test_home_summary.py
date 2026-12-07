"""Agregados del Inicio (§8): normal y excepcional, pendientes y serie mensual."""
from datetime import date
from decimal import Decimal

from app.domain import balances as b
from app.domain.balances import Pending, Split
from app.models import AllocationKind as K
from app.models import PersonEntryKind as E
from app.models import TxType
from tests import factories as f

NOV = (date(2026, 11, 1), date(2026, 11, 30))
D = Decimal


def cid(db, name):
    return f.category(db, name).id


def test_excepcional_separado(db):
    f.classified_tx(db, "-480.00", "Coche", is_exceptional=True)
    f.classified_tx(db, "-20.00", "Coche")
    assert b.spending_split(db, *NOV)[cid(db, "Coche")] == Split(D("20.00"), D("480.00"))


def test_criterio5_devolucion_de_viajes_resta_de_viajes(db):
    f.classified_tx(db, "-300.00", "Viajes")
    f.classified_tx(db, "-180.00", "Viajes")
    f.classified_tx(db, "200.00", "Viajes", is_refund=True)
    assert b.spending_split(db, *NOV)[cid(db, "Viajes")] == Split(D("280.00"), D("0"))
    assert b.income_total(db, *NOV) == D("0")


def test_devolucion_mayor_que_el_gasto(db):
    f.classified_tx(db, "24.00", "Compras", is_refund=True)
    assert b.spending_split(db, *NOV)[cid(db, "Compras")] == Split(D("-24.00"), D("0"))


def test_entradas_cuentan_como_normal(db):
    p = f.person(db)
    f.person_entry(db, p, E.paid_for_me, "-15.00", "Ocio")
    f.person_entry(db, p, E.forgiven, "-10.00", "Comer fuera")
    f.person_entry(db, p, E.treated, "5.00", "Ocio")
    out = b.spending_split(db, *NOV)
    assert out[cid(db, "Ocio")] == Split(D("10.00"), D("0"))
    assert out[cid(db, "Comer fuera")] == Split(D("10.00"), D("0"))


def test_entrada_y_anulacion_suman_cero(db):
    p = f.person(db)
    f.person_entry(db, p, E.paid_for_me, "-15.00", "Ocio")
    f.person_entry(db, p, E.paid_for_me, "15.00", "Ocio")
    assert b.spending_by_category(db, *NOV).get(cid(db, "Ocio"), D("0")) == D("0")


def test_ajuste_y_pagos_de_personas_no_cuentan(db):
    p = f.person(db)
    f.person_entry(db, p, E.adjustment, "10.00")
    f.classified_tx(db, "20.00", None, [(K.person_payment, "20.00", p)])
    f.classified_tx(db, "-15.00", None, [(K.person_payment, "-15.00", p)])
    assert b.spending_split(db, *NOV) == {}
    assert b.income_total(db, *NOV) == D("0")


def test_pendientes(db):
    f.tx(db, "-30.00")
    traspaso = f.tx(db, "-3000.00")
    traspaso.type = TxType.transfer
    f.tx(db, "20.00")
    f.tx(db, "-99.00", booked_at=date(2026, 10, 31))
    db.flush()
    assert b.pending_totals(db, *NOV) == Pending(3, D("3030.00"), D("20.00"))
    assert b.spending_split(db, *NOV) == {}


def test_monthly(db):
    f.classified_tx(db, "-100.00", "Super", booked_at=date(2026, 9, 5))
    f.classified_tx(db, "-50.00", "Coche", is_exceptional=True, booked_at=date(2026, 11, 2))
    f.classified_tx(db, "1000.00", "Nómina", booked_at=date(2026, 11, 28))
    f.tx(db, "-7.00", booked_at=date(2026, 11, 3))
    months = b.monthly(db, date(2026, 9, 1), date(2026, 11, 30))
    assert [m.month for m in months] == [date(2026, 9, 1), date(2026, 10, 1), date(2026, 11, 1)]
    sep, oct_, nov = months
    assert (sep.normal, sep.exceptional, sep.pending) == (D("100.00"), D("0"), 0)
    assert (oct_.normal, oct_.exceptional, oct_.income, oct_.pending) == (D("0"), D("0"), D("0"), 0)
    assert (nov.normal, nov.exceptional, nov.income, nov.pending) == (D("0"), D("50.00"), D("1000.00"), 1)
    assert nov.saving == D("950.00")
