"""Invariante: Σ asignaciones = importe del movimiento (§11, regla 5)."""
from decimal import Decimal

from sqlalchemy import text

from app.models import AllocationKind as K
from tests import factories as f
from tests.dbutil import violates


def _check(db):
    db.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))


def test_mine_igual_al_importe_pasa(db):
    f.tx(db, "-80.00")
    _check(db)


def test_division_que_cuadra_pasa(db):
    ana, juan = f.person(db), f.person(db)
    f.tx(db, "-80.00", allocations=[(K.mine, "-26.67", None), (K.invited, "-26.67", ana), (K.owed, "-26.66", juan)])
    _check(db)


def test_suma_que_no_cuadra_falla(db):
    juan = f.person(db)
    with violates(db, "asignaciones"):
        f.tx(db, "-80.00", allocations=[(K.mine, "-26.67", None), (K.owed, "-26.67", juan)])


def test_movimiento_sin_asignaciones_falla(db):
    with violates(db, "asignaciones"):
        f.tx(db, "-80.00", allocations=[])


def test_cambiar_importe_sin_reasignar_falla(db):
    t = f.tx(db, "-80.00")
    _check(db)
    db.execute(text("SET CONSTRAINTS ALL DEFERRED"))
    with violates(db, "asignaciones"):
        t.amount_eur = Decimal("-90.00")


def test_mine_con_persona_falla(db):
    ana = f.person(db)
    with violates(db, "ck_allocation_person"):
        f.tx(db, "-10.00", allocations=[(K.mine, "-10.00", ana)])


def test_owed_sin_persona_falla(db):
    with violates(db, "ck_allocation_person"):
        f.tx(db, "-10.00", allocations=[(K.owed, "-10.00", None)])
