"""La migración 0002 aplicada sobre un estado v1 representativo (§11 de la spec v2)."""
import uuid

import pytest
from sqlalchemy import inspect, text

from tests.dbutil import fresh_database, upgrade

EXPENSE = ["Super", "Comer fuera", "Ocio", "Coche", "Transporte", "Piso",
           "Viajes", "Regalos", "Suscripciones", "Compras", "Salud", "Otros"]
INCOME = ["Nómina", "Alquiler", "Otros ingresos"]

ACC_A, ACC_B = uuid.uuid4(), uuid.uuid4()
CAT_SUPER, CAT_REST, CAT_NOMINA = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
GROUP = uuid.uuid4()
TX = {name: uuid.uuid4() for name in ["revisado", "regla", "pendiente", "trf_out", "trf_in"]}


def _seed_v1(conn):
    conn.execute(text("insert into accounts (id, name, bank) values (:a, 'imagin', 'CaixaBank'), (:b, 'revolut', 'Revolut')"),
                 {"a": ACC_A, "b": ACC_B})
    conn.execute(text("insert into categories (id, name, kind, is_seed) values "
                      "(:s, 'supermercado', 'expense', true), (:r, 'restaurantes y bares', 'expense', true), "
                      "(:n, 'nómina', 'income', true)"),
                 {"s": CAT_SUPER, "r": CAT_REST, "n": CAT_NOMINA})
    rows = [
        # nombre, cuenta, importe, type, categoría, review, class_source, transfer_group
        ("revisado", ACC_A, "-23.45", "expense", CAT_SUPER, "reviewed", "manual", None),
        ("regla", ACC_B, "-12.00", "expense", CAT_REST, "auto", "rule", None),
        ("pendiente", ACC_B, "1500.00", "income", None, "pending_review", None, None),
        ("trf_out", ACC_A, "-300.00", "transfer", None, "auto", None, GROUP),
        ("trf_in", ACC_B, "300.00", "transfer", None, "auto", None, GROUP),
    ]
    for i, (name, acc, amount, type_, cat, review, source, group) in enumerate(rows):
        conn.execute(
            text("insert into transactions (id, account_id, booked_at, amount, amount_eur, description_raw, type, "
                 "category_id, review, class_source, transfer_group, dedup_hash) values "
                 "(:id, :acc, '2026-07-01', :amount, :amount, :desc, :type, :cat, :review, :source, :group, :hash)"),
            {"id": TX[name], "acc": acc, "amount": amount, "desc": f"MOV {name}", "type": type_, "cat": cat,
             "review": review, "source": source, "group": group, "hash": f"h{i}"},
        )
    conn.execute(text("insert into rules (id, priority, matcher, category_id) values "
                      "(:id, 10, '{\"field\":\"description_raw\",\"op\":\"icontains\",\"value\":\"MOV\"}', :c)"),
                 {"id": uuid.uuid4(), "c": CAT_REST})
    tag = uuid.uuid4()
    conn.execute(text("insert into tags (id, name) values (:t, 'novia')"), {"t": tag})
    conn.execute(text("insert into transaction_tags values (:tx, :t)"), {"tx": TX["regla"], "t": tag})


@pytest.fixture(scope="module")
def migrated():
    eng = fresh_database("finanzas_migration_test")
    upgrade(eng, "0001")
    with eng.begin() as conn:
        _seed_v1(conn)
    upgrade(eng, "head")
    with eng.connect() as conn:
        yield conn
    eng.dispose()


def _scalar(conn, sql, **kw):
    return conn.execute(text(sql), kw).scalar_one()


def test_movimientos_conservados_y_sin_clasificar(migrated):
    assert _scalar(migrated, "select count(*) from transactions") == 5
    assert _scalar(migrated, "select count(*) from transactions where status = 'pending'") == 5
    assert _scalar(migrated, "select count(*) from transactions where category_id is not null") == 0


def test_traspasos_vuelven_al_signo_y_conservan_la_pista(migrated):
    rows = migrated.execute(text("select id, type, transfer_group from transactions where id in (:a, :b)"),
                            {"a": TX["trf_out"], "b": TX["trf_in"]}).all()
    by_id = {r.id: r for r in rows}
    assert by_id[TX["trf_out"]].type == "expense"
    assert by_id[TX["trf_in"]].type == "income"
    assert {r.transfer_group for r in rows} == {GROUP}


def test_tablas_y_columnas_v1_eliminadas(migrated):
    insp = inspect(migrated)
    tables = set(insp.get_table_names())
    assert not tables & {"tags", "transaction_tags", "debts"}
    cols = {c["name"] for c in insp.get_columns("transactions")}
    assert not cols & {"parent_id", "review", "class_source"}
    assert {"booked_time", "is_exceptional", "is_refund", "status"} <= cols
    assert _scalar(migrated, "select count(*) from rules") == 0


def test_taxonomia_nueva(migrated):
    rows = migrated.execute(text("select name, kind, position, active from categories order by kind, position")).all()
    assert [(r.name, r.position) for r in rows if r.kind == "expense"] == [(n, i) for i, n in enumerate(EXPENSE, 1)]
    assert [(r.name, r.position) for r in rows if r.kind == "income"] == [(n, i) for i, n in enumerate(INCOME, 1)]
    assert all(r.active for r in rows)


def test_una_asignacion_mine_por_movimiento(migrated):
    rows = migrated.execute(text(
        "select t.amount_eur, a.kind, a.amount, a.person_id from transactions t join allocations a on a.transaction_id = t.id"
    )).all()
    assert len(rows) == 5
    assert all(r.kind == "mine" and r.amount == r.amount_eur and r.person_id is None for r in rows)


def test_evento_importado_por_movimiento(migrated):
    rows = migrated.execute(text("select actor, before, after from classification_events")).all()
    assert len(rows) == 5
    assert _scalar(migrated, "select count(distinct transaction_id) from classification_events") == 5
    for r in rows:
        assert r.actor == "import" and r.before is None
        assert r.after["status"] == "pending" and r.after["category_id"] is None
        assert r.after["allocations"][0]["kind"] == "mine"


def test_periodo_csv_abierto_por_cuenta(migrated):
    rows = migrated.execute(text("select account_id, channel, valid_from, valid_to from account_channel_periods")).all()
    assert {r.account_id for r in rows} == {ACC_A, ACC_B}
    assert all(r.channel == "csv" and r.valid_from is None and r.valid_to is None for r in rows)


def test_enums_v1_eliminados(migrated):
    types = {r[0] for r in migrated.execute(text("select typname from pg_type where typtype = 'e'"))}
    assert not types & {"tx_status", "review_status", "classification_source", "debt_direction", "debt_status"}
