"""Invariante: una cuenta nunca tiene dos canales para el mismo día (§5.4)."""
from datetime import date

from app.models import AccountChannelPeriod as P, Channel
from tests import factories as f
from tests.dbutil import violates

D13 = date(2026, 11, 13)


def _period(db, acc, channel, valid_from=None, valid_to=None):
    db.add(P(account_id=acc.id, channel=channel, valid_from=valid_from, valid_to=valid_to))
    db.flush()


def test_periodos_solapados_misma_cuenta_falla(db):
    acc = f.account(db)
    _period(db, acc, Channel.csv)
    with violates(db, "ex_channel_periods_overlap"):
        _period(db, acc, Channel.api, valid_from=D13)


def test_periodos_contiguos_pasan(db):
    acc = f.account(db)
    _period(db, acc, Channel.csv, valid_to=D13)
    _period(db, acc, Channel.api, valid_from=D13)


def test_misma_fecha_en_otra_cuenta_pasa(db):
    _period(db, f.account(db), Channel.csv)
    _period(db, f.account(db), Channel.csv)


def test_desde_mayor_que_hasta_falla(db):
    acc = f.account(db)
    with violates(db, "ck_channel_period_range"):
        _period(db, acc, Channel.csv, valid_from=D13, valid_to=date(2026, 11, 1))
