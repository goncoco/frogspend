"""Pasada diaria del sync (§5.2) con un banco falso: nunca llama a Enable Banking."""
import copy
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import select

from app.domain.sync_periods import enable_sync
from app.importing.eb_client import EBConsentInvalid, EBError, EBRateLimited
from app.models import BankLink, Category, ClassificationEvent, ImportBatch, Rule, SyncRun, Transaction, TxStatus
from app.sync import failing_days, sync_account, sync_all
from tests import factories

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 11, 28)


def fixture(name):
    return json.loads((FIX / f"eb_{name}.json").read_text())


class FakeBank:
    """Devuelve lo que se le dé por cuenta y apunta cada consulta."""

    def __init__(self, txs_by_uid=None, error=None):
        self.txs_by_uid = txs_by_uid or {}
        self.error = error
        self.calls: list[tuple[str, date]] = []
        self.max_pages: list[int] = []

    def transactions(self, account_uid, date_from, max_pages=5):
        self.calls.append((account_uid, date_from))
        self.max_pages.append(max_pages)
        if self.error:
            raise self.error
        return copy.deepcopy(self.txs_by_uid.get(account_uid, []))


def _on(db, acc, last=date(2026, 11, 15), uid=None):
    """Cuenta con permiso, un movimiento por CSV del día `last` y el sync encendido."""
    db.add(BankLink(account_id=acc.id, session_id="s", account_uid=uid or acc.name, valid_until=datetime(2027, 5, 11, tzinfo=timezone.utc)))
    factories.tx(db, "-1.00", acc, booked_at=last)
    enable_sync(db, acc, last + timedelta(days=1))
    db.flush()


def _api_txs(db, acc):
    return db.scalars(select(Transaction).where(Transaction.account_id == acc.id, Transaction.external_id.is_not(None))
                      .order_by(Transaction.booked_at)).all()


def test_sync_entra_por_el_pipeline(db, accounts):
    acc = accounts["revolut"]
    _on(db, acc)
    cat = db.scalar(select(Category).where(Category.name == "Super"))
    db.add(Rule(priority=10, matcher={"field": "normalized", "op": "iexact", "value": "MERCADONA VALENCIA WAYLET"}, category_id=cat.id))
    db.flush()
    run = sync_account(db, FakeBank({"revolut": fixture("revolut")}), acc, TODAY)
    assert run.ok and run.imported == 4 and run.pending == 3
    txs = {t.external_id: t for t in _api_txs(db, acc)}
    assert set(txs) == {"rv-0001", "rv-0003", "rv-0004", "rv-0005"}
    assert txs["rv-0001"].status == TxStatus.classified  # la regla del usuario
    assert txs["rv-0003"].counterparty == "Ana Garcia Lopez" and txs["rv-0003"].bank_code == "TRANSFER"
    events = db.scalars(select(ClassificationEvent).where(ClassificationEvent.transaction_id == txs["rv-0003"].id)).all()
    assert [e.actor for e in events] == ["import"]
    assert db.get(ImportBatch, txs["rv-0003"].import_batch_id).source == "enable_banking"


def test_sync_ventanas_solapadas_no_duplica(db, accounts):
    acc = accounts["revolut"]
    _on(db, acc)
    bank = FakeBank({"revolut": fixture("revolut")})
    sync_account(db, bank, acc, TODAY)
    run = sync_account(db, bank, acc, date(2026, 11, 29))
    assert run.ok and run.imported == 1  # solo el del 28, que ayer era de un día abierto
    assert len(_api_txs(db, acc)) == 5


def test_pdng_luego_book_una_vez(db, accounts):
    acc = accounts["revolut"]
    _on(db, acc)
    txs = fixture("revolut")
    sync_account(db, FakeBank({"revolut": txs}), acc, TODAY)
    for t in txs:
        if t["entry_reference"] == "rv-0002":
            t["status"] = "BOOK"
    sync_account(db, FakeBank({"revolut": txs}), acc, date(2026, 11, 29))
    sync_account(db, FakeBank({"revolut": txs}), acc, date(2026, 11, 30))
    assert [t.external_id for t in _api_txs(db, acc)].count("rv-0002") == 1


def test_fuera_del_periodo_api_no_entra(db, accounts):
    acc = accounts["revolut"]
    _on(db, acc, last=date(2026, 11, 21))  # API desde el 22: los del 20 y 21 son del CSV
    run = sync_account(db, FakeBank({"revolut": fixture("revolut")}), acc, TODAY)
    assert {t.external_id for t in _api_txs(db, acc)} == {"rv-0003", "rv-0004", "rv-0005"}
    assert run.imported == 3


def test_date_from_menos_7_acotado_a_89_en_imagin(db, accounts):
    acc = accounts["revolut"]
    _on(db, acc, last=date(2026, 11, 15))
    bank = FakeBank()
    sync_account(db, bank, acc, TODAY)
    assert bank.calls == [("revolut", date(2026, 11, 8))]
    im = accounts["imagin"]
    _on(db, im, last=date(2026, 11, 15))
    bank = FakeBank()
    sync_account(db, bank, im, date(2027, 2, 10))  # 7 días antes del último sería el 8 nov: más de 89 días
    assert bank.calls == [("imagin", date(2026, 11, 13))]


def test_hueco_no_llama_y_lo_dice(db, accounts):
    """Revisión I1: si el banco ya no llega al día siguiente al último movimiento, pedir quedaría con un
    hueco que nadie trae. No se llama y la pasada falla con «hueco»: hay que apagar y subir un CSV."""
    im = accounts["imagin"]
    _on(db, im, last=date(2026, 11, 15))
    bank = FakeBank({"imagin": fixture("imagin")})
    run = sync_account(db, bank, im, date(2027, 3, 1))
    assert bank.calls == [] and not run.ok and run.error == "hueco"


def test_paginas_por_banco(db, accounts):
    """Revisión I2: imagin corta tras unas 4 consultas al día; una pasada no puede gastarlas todas."""
    for name, pages in (("imagin", 3), ("revolut", 5)):
        _on(db, accounts[name])
        bank = FakeBank()
        sync_account(db, bank, accounts[name], TODAY)
        assert bank.max_pages == [pages]


def test_demasiadas_paginas_es_paginas(db, accounts):
    acc = accounts["imagin"]
    _on(db, acc)
    assert sync_account(db, FakeBank(error=EBError("demasiadas páginas")), acc, TODAY).error == "paginas"


def test_referencia_repetida_en_la_respuesta(db, accounts):
    """Revisión M3: el mismo entry_reference dos veces en una respuesta entra una vez y no rompe la pasada."""
    acc = accounts["revolut"]
    _on(db, acc)
    txs = fixture("revolut")
    run = sync_account(db, FakeBank({"revolut": txs + [copy.deepcopy(txs[0])]}), acc, TODAY)
    assert run.ok and run.imported == 4


def test_429_no_guarda_y_no_reintenta(db, accounts):
    acc = accounts["imagin"]
    _on(db, acc)
    bank = FakeBank(error=EBRateLimited("HTTP 429"))
    run = sync_account(db, bank, acc, TODAY)
    assert not run.ok and run.error == "limite" and run.imported == 0
    assert len(bank.calls) == 1 and _api_txs(db, acc) == []


def test_segunda_pasada_del_dia_no_llama(db, accounts):
    acc = accounts["imagin"]
    _on(db, acc)
    sync_account(db, FakeBank(error=EBRateLimited("HTTP 429")), acc, TODAY)
    bank = FakeBank({"imagin": fixture("imagin")})
    run = sync_account(db, bank, acc, TODAY)
    assert bank.calls == [] and run.error == "limite"


@pytest.mark.parametrize("error, code", [
    (EBConsentInvalid("HTTP 401"), "permiso"),
    (EBError("sin respuesta de Enable Banking (ConnectTimeout)"), "red"),
    (EBError("HTTP 500"), "otro"),
])
def test_errores_del_banco(db, accounts, error, code):
    acc = accounts["imagin"]
    _on(db, acc)
    assert sync_account(db, FakeBank(error=error), acc, TODAY).error == code


def test_formato_raro_es_formato(db, accounts):
    acc = accounts["revolut"]
    _on(db, acc)
    txs = fixture("revolut")
    txs[3]["transaction_amount"]["currency"] = "USD"
    run = sync_account(db, FakeBank({"revolut": txs}), acc, TODAY)
    assert run.error == "formato" and _api_txs(db, acc) == []


def test_sin_sync_encendido_no_llama(db, accounts):
    bank = FakeBank()
    assert sync_account(db, bank, accounts["revolut"], TODAY) is None
    assert bank.calls == []


def test_un_banco_falla_el_otro_sigue(engine, db, accounts):
    _on(db, accounts["imagin"])
    _on(db, accounts["revolut"])
    bank = FakeBank({"revolut": fixture("revolut")})
    real = bank.transactions

    def flaky(uid, date_from, max_pages=5):
        if uid == "imagin":
            raise EBRateLimited("HTTP 429")
        return real(uid, date_from, max_pages)

    bank.transactions = flaky
    runs = {db.get(type(accounts["imagin"]), r.account_id).name: r for r in sync_all(db, bank, TODAY)}
    assert runs["imagin"].error == "limite" and runs["revolut"].ok


def test_failing_days(db, accounts):
    acc = accounts["imagin"]
    for day, ok in ((date(2026, 11, 25), True), (date(2026, 11, 26), False), (date(2026, 11, 27), False)):
        db.add(SyncRun(account_id=acc.id, run_date=day, ok=ok, error=None if ok else "limite"))
    db.flush()
    assert failing_days(db, acc, date(2026, 11, 27)) == 2
    assert failing_days(db, acc, date(2026, 11, 28)) == 2  # hoy aún no ha pasado: cuenta hasta ayer
    assert failing_days(db, acc, date(2026, 11, 30)) == 0  # se paró hace días: ya no es «seguido»


def test_load_sessions_elige_la_cuenta_en_euros(db, accounts, tmp_path):
    from app.sync import load_sessions

    class Details(FakeBank):
        def account_details(self, uid):
            self.calls.append((uid, None))
            return {"currency": "EUR" if uid == "rv-eur" else "PLN"}

    f = tmp_path / "eb_sessions.json"
    f.write_text(json.dumps({
        "imagin": {"session_id": "s-im", "accounts": ["im-1"], "valid_until": "2027-05-11T20:28:13.788603Z"},
        "Revolut": {"session_id": "s-rv", "accounts": ["rv-pln", "rv-eur"], "valid_until": "2027-05-11T20:28:13Z"},
    }))
    bank = Details()
    db.commit = db.flush  # el test vive en una transacción que se deshace al acabar
    assert sorted(load_sessions(db, bank, f)) == ["imagin", "revolut"]
    links = {link.account_id: link for link in db.scalars(select(BankLink))}
    assert links[accounts["revolut"].id].account_uid == "rv-eur"
    assert links[accounts["imagin"].id].account_uid == "im-1"
    assert ("im-1", None) not in bank.calls  # imagin: ninguna consulta
