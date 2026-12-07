"""Encender y apagar el sync mueve los periodos de canal (§5.4) sin huecos ni solapes."""
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import select

from app.domain.sync_periods import SyncBlocked, api_period, disable_sync, enable_check, enable_sync
from app.models import AccountChannelPeriod, BankLink, Channel, SyncRun, Transaction
from app.pipeline.run import run_import
from tests import factories

TODAY = date(2026, 11, 27)


def _link(db, acc, until=datetime(2027, 5, 11, tzinfo=timezone.utc)):
    db.add(BankLink(account_id=acc.id, session_id="s", account_uid="u", valid_until=until))
    db.flush()


def _periods(db, acc):
    rows = db.scalars(select(AccountChannelPeriod).where(AccountChannelPeriod.account_id == acc.id)
                      .order_by(AccountChannelPeriod.valid_from.nulls_first())).all()
    return [(p.channel.value, p.valid_from, p.valid_to) for p in rows]


def _last(db, acc, day):
    factories.tx(db, "-1.00", acc, booked_at=day)


def _ok_run(db, acc, day):
    db.add(SyncRun(account_id=acc.id, run_date=day, ok=True))
    db.flush()


def test_encender_abre_api_desde_l_mas_1(db, accounts):
    acc = accounts["imagin"]
    _link(db, acc)
    _last(db, acc, date(2026, 11, 26))
    assert enable_sync(db, acc, TODAY) == date(2026, 11, 27)
    assert _periods(db, acc) == [("csv", None, date(2026, 11, 27)), ("api", date(2026, 11, 27), None)]
    assert api_period(db, acc).valid_from == date(2026, 11, 27)


def test_encender_con_hueco_imagin(db, accounts):
    acc = accounts["imagin"]
    _link(db, acc)
    _last(db, acc, date(2026, 8, 4))
    with pytest.raises(SyncBlocked) as e:
        enable_check(db, acc, TODAY)
    assert e.value.code == "hueco"
    assert e.value.detail == {"desde": date(2026, 8, 30), "falta_desde": date(2026, 8, 5), "ultimo": date(2026, 8, 4)}
    assert api_period(db, acc) is None


def test_revolut_sin_hueco(db, accounts):
    acc = accounts["revolut"]
    _link(db, acc)
    _last(db, acc, date(2026, 8, 4))
    assert enable_sync(db, acc, TODAY) == date(2026, 8, 5)


def test_csv_de_hoy_bloquea(db, accounts):
    acc = accounts["revolut"]
    _link(db, acc)
    _last(db, acc, TODAY)
    with pytest.raises(SyncBlocked) as e:
        enable_check(db, acc, TODAY)
    assert e.value.code == "csv_hoy"


def test_csv_exportado_el_mismo_dia_bloquea_aunque_sea_otro_dia(db, accounts):
    """Revisión I3: el CSV se importó el sábado con movimientos del sábado; el domingo encender
    dejaría sin traer lo del sábado por la tarde. Si se importa otro CSV el lunes, ya vale."""
    from app.models import ImportBatch

    acc = accounts["revolut"]
    _link(db, acc)
    _last(db, acc, date(2026, 11, 21))
    db.add(ImportBatch(source="csv_revolut", file_name="sab.csv", imported_at=datetime(2026, 11, 21, 18, 0, tzinfo=timezone.utc)))
    db.flush()
    with pytest.raises(SyncBlocked) as e:
        enable_check(db, acc, date(2026, 11, 22))
    assert e.value.code == "csv_hoy" and e.value.detail == {"ultimo": date(2026, 11, 21)}
    # Madrid: el 21 a las 23:30 UTC ya es el 22, así que ese CSV sí tenía el 21 entero
    db.add(ImportBatch(source="csv_revolut", file_name="lun.csv", imported_at=datetime(2026, 11, 21, 23, 30, tzinfo=timezone.utc)))
    db.flush()
    assert enable_check(db, acc, date(2026, 11, 23)) == date(2026, 11, 22)


def test_sin_link_bloquea(db, accounts):
    acc = accounts["revolut"]
    _last(db, acc, date(2026, 11, 20))
    with pytest.raises(SyncBlocked) as e:
        enable_check(db, acc, TODAY)
    assert e.value.code == "sin_permiso"


def test_permiso_caducado_bloquea(db, accounts):
    acc = accounts["revolut"]
    _link(db, acc, until=datetime(2026, 11, 1, tzinfo=timezone.utc))
    _last(db, acc, date(2026, 11, 20))
    with pytest.raises(SyncBlocked) as e:
        enable_check(db, acc, TODAY)
    assert e.value.code == "sin_permiso"


def test_sin_movimientos_bloquea(db, accounts):
    acc = accounts["revolut"]
    _link(db, acc)
    with pytest.raises(SyncBlocked) as e:
        enable_check(db, acc, TODAY)
    assert e.value.code == "sin_movimientos"


def test_encender_dos_veces(db, accounts):
    acc = accounts["revolut"]
    _link(db, acc)
    _last(db, acc, date(2026, 11, 20))
    enable_sync(db, acc, TODAY)
    with pytest.raises(SyncBlocked) as e:
        enable_check(db, acc, TODAY)
    assert e.value.code == "ya_encendido"


def test_apagar_cierra_en_la_ultima_pasada_buena(db, accounts):
    """La pasada del día D trae hasta D−1: el CSV vuelve desde D, aunque hoy sea más tarde."""
    acc = accounts["revolut"]
    _link(db, acc)
    _last(db, acc, date(2026, 8, 4))
    enable_sync(db, acc, date(2026, 11, 20))
    _ok_run(db, acc, date(2026, 11, 24))
    db.add(SyncRun(account_id=acc.id, run_date=date(2026, 11, 25), ok=False, error="limite"))
    assert disable_sync(db, acc, TODAY) == date(2026, 11, 24)
    assert _periods(db, acc) == [
        ("csv", None, date(2026, 8, 5)), ("api", date(2026, 8, 5), date(2026, 11, 24)), ("csv", date(2026, 11, 24), None),
    ]


def test_apagar_sin_pasada_buena_deshace_el_encendido(db, accounts):
    acc = accounts["revolut"]
    _link(db, acc)
    _last(db, acc, date(2026, 11, 26))
    enable_sync(db, acc, TODAY)
    assert disable_sync(db, acc, TODAY) is None
    assert _periods(db, acc) == [("csv", None, None)]


def test_apagar_apagado(db, accounts):
    with pytest.raises(SyncBlocked) as e:
        disable_sync(db, accounts["revolut"], TODAY)
    assert e.value.code == "ya_apagado"


def test_reencender_tras_apagar(db, accounts):
    """El último movimiento es de la API (antes de que volviera el CSV): el periodo nuevo empieza donde el CSV."""
    acc = accounts["revolut"]
    _link(db, acc)
    _last(db, acc, date(2026, 8, 4))
    enable_sync(db, acc, date(2026, 11, 20))
    _last(db, acc, date(2026, 11, 22))
    _ok_run(db, acc, date(2026, 11, 24))
    disable_sync(db, acc, date(2026, 11, 25))  # CSV desde el 24
    assert enable_sync(db, acc, TODAY) == date(2026, 11, 24)
    # El CSV no llegó a tener ningún día: se quita y la API sigue donde estaba
    assert _periods(db, acc) == [("csv", None, date(2026, 8, 5)), ("api", date(2026, 8, 5), None)]


def test_reencender_con_csv_nuevo(db, accounts):
    acc = accounts["revolut"]
    _link(db, acc)
    _last(db, acc, date(2026, 8, 4))
    enable_sync(db, acc, date(2026, 11, 10))
    _ok_run(db, acc, date(2026, 11, 12))
    disable_sync(db, acc, date(2026, 11, 13))  # CSV desde el 12
    _last(db, acc, date(2026, 11, 20))  # llega un CSV hasta el 20
    assert enable_sync(db, acc, TODAY) == date(2026, 11, 21)
    assert _periods(db, acc)[-2:] == [("csv", date(2026, 11, 12), date(2026, 11, 21)), ("api", date(2026, 11, 21), None)]


def test_criterio6_csv_solapado_no_duplica(db, accounts):
    """Criterio 6: se apaga el sync y un CSV que solapa solo mete lo que va desde que vuelve el CSV."""
    acc = accounts["revolut"]
    _link(db, acc)
    _last(db, acc, date(2026, 6, 30))
    enable_sync(db, acc, date(2026, 7, 1))  # API desde el 1 jul
    for day, amount in ((date(2026, 7, 1), "-23.45"), (date(2026, 7, 2), "300.00")):  # lo que trajo el sync
        t = factories.tx(db, amount, acc, booked_at=day)
        t.external_id = f"rv-{day}"
    _ok_run(db, acc, date(2026, 7, 3))  # trajo hasta el 2 jul
    assert disable_sync(db, acc, date(2026, 7, 4)) == date(2026, 7, 3)
    before = db.scalar(select(Transaction.id).where(Transaction.account_id == acc.id).limit(1))
    assert before is not None
    result = run_import(db, (Path(__file__).parent / "fixtures" / "revolut_sample.csv").read_bytes(), "revolut.csv")
    new = db.scalars(select(Transaction).where(Transaction.account_id == acc.id, Transaction.external_id.is_(None),
                                               Transaction.booked_at >= date(2026, 7, 1))).all()
    assert new and all(t.booked_at >= date(2026, 7, 3) for t in new)
    assert result["skipped_other_channel"] == 4  # los tres del 1 jul y el del 2 jul
