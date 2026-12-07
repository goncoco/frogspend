"""Invariantes de personas (migración 0004): entradas append-only, nombres únicos."""
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.models import PersonAlias, PersonEntry, PersonEntryKind
from tests import factories as f
from tests.dbutil import violates


def _entry(db, kind=PersonEntryKind.adjustment, amount="-10.00"):
    e = PersonEntry(person_id=f.person(db).id, amount=Decimal(amount), kind=kind, date=date(2026, 11, 13))
    db.add(e)
    db.flush()
    return e


def test_entrada_no_se_actualiza(db):
    e = _entry(db)
    with violates(db, "append-only"):
        db.execute(text("UPDATE person_entries SET amount = 5 WHERE id = :id"), {"id": e.id})


def test_entrada_no_se_borra(db):
    e = _entry(db)
    with violates(db, "append-only"):
        db.execute(text("DELETE FROM person_entries WHERE id = :id"), {"id": e.id})


def test_entradas_no_se_truncan(db):
    _entry(db)
    with violates(db, "append-only"):
        db.execute(text("TRUNCATE person_entries CASCADE"))


def test_entrada_importe_cero_rechazada(db):
    with violates(db, "ck_person_entry_amount"):
        _entry(db, amount="0")


def test_anulacion_apunta_a_la_original(db):
    e = _entry(db)
    r = PersonEntry(person_id=e.person_id, amount=Decimal("10.00"), kind=e.kind, date=e.date, reverts_entry_id=e.id)
    db.add(r)
    db.flush()
    with violates(db, "unique"):
        db.add(PersonEntry(person_id=e.person_id, amount=Decimal("10.00"), kind=e.kind, date=e.date, reverts_entry_id=e.id))


def test_alias_repetido_rechazado(db):
    a, b = f.person(db), f.person(db)
    db.add(PersonAlias(person_id=a.id, alias="Juan García", alias_norm="juan garcia"))
    db.flush()
    with violates(db, "unique"):
        db.add(PersonAlias(person_id=b.id, alias="JUAN GARCIA", alias_norm="juan garcia"))


def test_nombre_de_persona_unico_sin_mayusculas(db):
    f.person(db, "Juan")
    with violates(db, "ux_persons_name_ci"):
        f.person(db, "juan")


@pytest.mark.parametrize("kind", list(PersonEntryKind))
def test_tipos_de_entrada(db, kind):
    _entry(db, kind=kind)


def test_tipos_de_entrada_son_los_cuatro():
    assert {k.value for k in PersonEntryKind} == {"adjustment", "paid_for_me", "forgiven", "treated"}
