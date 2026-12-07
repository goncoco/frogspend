"""Invariantes de la 0007 (paso 7a): un permiso por cuenta, pasadas con motivo cerrado y
un movimiento de la API una sola vez por cuenta."""
import uuid
from datetime import date, datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import BankLink, SyncRun
from tests import factories


def _link(db, acc):
    link = BankLink(account_id=acc.id, session_id="s", account_uid="u", valid_until=datetime(2027, 5, 11, tzinfo=timezone.utc))
    db.add(link)
    db.flush()
    return link


def test_un_link_por_cuenta(db, accounts):
    _link(db, accounts["imagin"])
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            _link(db, accounts["imagin"])


def test_run_fallida_necesita_motivo(db, accounts):
    db.add(SyncRun(account_id=accounts["imagin"].id, run_date=date(2026, 11, 28), ok=True))
    db.flush()
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.add(SyncRun(account_id=accounts["imagin"].id, run_date=date(2026, 11, 28), ok=False))
            db.flush()


def test_run_motivo_cerrado(db, accounts):
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.add(SyncRun(account_id=accounts["imagin"].id, run_date=date(2026, 11, 28), ok=False, error="cualquiera"))
            db.flush()
    db.add(SyncRun(account_id=accounts["imagin"].id, run_date=date(2026, 11, 28), ok=False, error="limite"))
    db.flush()


def test_external_id_unico_por_cuenta(db, accounts):
    a = factories.tx(db, "-1.00", accounts["revolut"])
    a.external_id = "rv-1"
    b = factories.tx(db, "-1.00", accounts["imagin"])
    b.external_id = "rv-1"  # otra cuenta: vale
    db.flush()
    c = factories.tx(db, "-2.00", accounts["revolut"])
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            c.external_id = "rv-1"
            db.flush()


def test_bank_code_admite_nulo(db, accounts):
    t = factories.tx(db, "-1.00", accounts["revolut"])
    assert t.bank_code is None
    t.bank_code = "TRANSFER"
    db.flush()
