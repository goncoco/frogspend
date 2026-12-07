"""Pipeline de import v2 sobre las fixtures anonimizadas."""
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select, update

from app.models import (
    AccountChannelPeriod,
    Allocation,
    AllocationKind,
    Category,
    Channel,
    ClassificationEvent,
    Rule,
    Transaction,
    TxStatus,
    TxType,
)
from app.pipeline.run import run_import

FIXTURES = Path(__file__).parent / "fixtures"
REVOLUT = (FIXTURES / "revolut_sample.csv").read_bytes()
REVOLUT_ROWS = 7  # COMPLETED en la fixture
IMAGIN_TRASPASO = "Concepto;Fecha;Importe;Saldo\nTRANSFERENCIA A REVOLUT;02/07/2026;-300,00EUR;1.000,00EUR\n".encode()


def _txs(db, account):
    return db.scalars(select(Transaction).where(Transaction.account_id == account.id).order_by(Transaction.booked_at)).all()


def _rule(db, value, category):
    cat = db.scalar(select(Category).where(Category.name == category))
    rule = Rule(priority=10, matcher={"field": "description_raw", "op": "icontains", "value": value}, category_id=cat.id)
    db.add(rule)
    db.flush()
    return rule, cat


def test_import_crea_mine_y_evento(db, accounts):
    result = run_import(db, REVOLUT, "revolut.csv")
    txs = _txs(db, accounts["revolut"])
    assert result["imported"] == len(txs) == REVOLUT_ROWS
    for t in txs:
        assert t.status == TxStatus.pending
        allocs = db.scalars(select(Allocation).where(Allocation.transaction_id == t.id)).all()
        assert [(a.kind, a.amount) for a in allocs] == [(AllocationKind.mine, t.amount_eur)]
        events = db.scalars(select(ClassificationEvent).where(ClassificationEvent.transaction_id == t.id)).all()
        assert [(e.actor, e.before) for e in events] == [("import", None)]
        assert events[0].after["status"] == "pending"
        assert events[0].after["allocations"] == [{"kind": "mine", "person_id": None, "amount": str(t.amount_eur)}]


def test_reimport_idempotente_y_rellena_hora(db, accounts):
    run_import(db, REVOLUT, "revolut.csv")
    db.execute(update(Transaction).values(booked_time=None))
    second = run_import(db, REVOLUT, "revolut.csv")
    assert second["imported"] == 0
    assert second["skipped_duplicates"] == REVOLUT_ROWS
    assert second["time_backfilled"] == REVOLUT_ROWS
    assert all(t.booked_time is not None for t in _txs(db, accounts["revolut"]))
    third = run_import(db, REVOLUT, "revolut.csv")
    assert third["imported"] == 0 and third["time_backfilled"] == 0


def test_reimport_rellena_fecha_de_pago_y_corrige_la_hora(db, accounts):
    """Los movimientos de Revolut importados antes guardaban la hora del cargo. Volver a subir el CSV
    rellena la fecha en que pagaste y pone la hora de pago, sin tocar la clasificación ni duplicar."""
    from datetime import time

    run_import(db, REVOLUT, "revolut.csv")
    db.execute(update(Transaction).values(paid_on=None, booked_time=time(23, 59, 59)))
    second = run_import(db, REVOLUT, "revolut.csv")
    assert second["imported"] == 0 and second["time_backfilled"] == REVOLUT_ROWS
    txs = _txs(db, accounts["revolut"])
    assert all(t.paid_on is not None and t.booked_time != time(23, 59, 59) for t in txs)
    mercadona = next(t for t in txs if t.description_raw == "Mercadona")
    assert mercadona.paid_on == date(2026, 7, 1) and mercadona.booked_time == time(9, 12, 44)


def test_csv_solapado_con_api_descarta(db, accounts):
    """Criterio 6: un CSV que solapa con un periodo de API solo importa lo de fuera."""
    cut = date(2026, 7, 4)
    db.execute(update(AccountChannelPeriod).where(AccountChannelPeriod.account_id == accounts["revolut"].id)
               .values(valid_to=cut))
    db.add(AccountChannelPeriod(account_id=accounts["revolut"].id, channel=Channel.api, valid_from=cut))
    db.flush()
    result = run_import(db, REVOLUT, "revolut.csv")
    assert result["skipped_other_channel"] == 2  # 04/07 y 06/07
    assert result["imported"] == REVOLUT_ROWS - 2
    assert all(t.booked_at < cut for t in _txs(db, accounts["revolut"]))


def test_traspaso_emparejado_solo_pista(db, accounts):
    run_import(db, REVOLUT, "revolut.csv")
    result = run_import(db, IMAGIN_TRASPASO, "imagin.csv")
    assert result["transfers_paired"] == 1
    out = _txs(db, accounts["imagin"])[0]
    inn = next(t for t in _txs(db, accounts["revolut"]) if t.amount_eur == 300)
    assert out.transfer_group is not None and out.transfer_group == inn.transfer_group
    assert (out.type, inn.type) == (TxType.expense, TxType.income)
    assert out.status == inn.status == TxStatus.pending


def test_regla_clasifica_con_evento(db, accounts):
    rule, cat = _rule(db, "mercadona", "Super")
    result = run_import(db, REVOLUT, "revolut.csv")
    assert result["by_rule"] == 1
    tx = next(t for t in _txs(db, accounts["revolut"]) if t.description_raw == "Mercadona")
    assert (tx.status, tx.category_id) == (TxStatus.classified, cat.id)
    events = db.scalars(select(ClassificationEvent).where(ClassificationEvent.transaction_id == tx.id)
                        .order_by(ClassificationEvent.id)).all()
    assert [e.actor for e in events] == ["import", f"rule:{rule.id}"]
    assert events[1].before["status"] == "pending"
    assert events[1].after["status"] == "classified" and events[1].after["category_id"] == str(cat.id)
    assert result["pending"] == REVOLUT_ROWS - 1


def test_regla_de_signo_contrario_no_aplica(db, accounts):
    _rule(db, "Payment from", "Super")
    result = run_import(db, REVOLUT, "revolut.csv")
    assert result["by_rule"] == 0
    tx = next(t for t in _txs(db, accounts["revolut"]) if t.amount_eur == 300)
    assert tx.status == TxStatus.pending and tx.category_id is None


def _normalized_rule(db, value, category):
    cat = db.scalar(select(Category).where(Category.name == category))
    rule = Rule(priority=10, matcher={"field": "normalized", "op": "icontains", "value": value}, category_id=cat.id)
    db.add(rule)
    db.flush()
    return rule, cat


def test_regla_normalized_clasifica_al_importar(db, accounts):
    rule, cat = _normalized_rule(db, "netflix", "Suscripciones")
    result = run_import(db, REVOLUT, "revolut.csv")
    assert result["by_rule"] == 1
    tx = next(t for t in _txs(db, accounts["revolut"]) if t.description_raw == "Netflix.com")
    assert (tx.status, tx.category_id) == (TxStatus.classified, cat.id)
    assert tx.is_exceptional is False and tx.is_refund is False
    allocs = db.scalars(select(Allocation).where(Allocation.transaction_id == tx.id)).all()
    assert [(a.kind, a.amount) for a in allocs] == [(AllocationKind.mine, tx.amount_eur)]
    assert rule.hit_count == 1


def test_regla_de_ingreso_no_toca_gastos(db, accounts):
    _normalized_rule(db, "o", "Nómina")  # "o" aparece en gastos e ingresos de la fixture
    result = run_import(db, REVOLUT, "revolut.csv")
    classified = [t for t in _txs(db, accounts["revolut"]) if t.status == TxStatus.classified]
    assert result["by_rule"] == len(classified) == 1
    assert classified[0].amount_eur > 0


def test_regla_exacta_al_importar(db, accounts):
    ocio = db.scalar(select(Category).where(Category.name == "Ocio"))
    subs = db.scalar(select(Category).where(Category.name == "Suscripciones"))
    exact = {"field": "normalized", "op": "iexact", "value": "APPLE.COM/BILL"}
    general = Rule(priority=10, matcher=exact, category_id=ocio.id)
    icloud = Rule(priority=20, matcher=exact, category_id=subs.id, amount=Decimal("-2.99"))
    db.add_all([general, icloud])
    db.flush()
    result = run_import(db, (FIXTURES / "revolut_apple.csv").read_bytes(), "apple.csv")
    assert result["by_rule"] == 2
    by_amount = {t.amount_eur: t for t in _txs(db, accounts["revolut"])}
    assert by_amount[Decimal("-2.99")].category_id == subs.id
    assert by_amount[Decimal("-0.99")].category_id == ocio.id
    last = db.scalar(select(ClassificationEvent).where(ClassificationEvent.transaction_id == by_amount[Decimal("-2.99")].id)
                     .order_by(ClassificationEvent.id.desc()).limit(1))
    assert last.actor == f"rule:{icloud.id}"
