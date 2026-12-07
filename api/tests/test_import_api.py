"""Importar desde el móvil (§5.3): POST /import por HTTP y GET /accounts."""
from pathlib import Path

from sqlalchemy import func, select

from app.models import ImportBatch, Transaction

REVOLUT = (Path(__file__).parent / "fixtures" / "revolut_sample.csv").read_bytes()


def upload(client, name, content):
    return client.post("/import", files={"file": (name, content, "text/csv")})


def test_importar_dos_veces(client, db, accounts):
    first = upload(client, "revolut.csv", REVOLUT)
    assert first.status_code == 200, first.text
    assert first.json()["imported"] == 7
    again = upload(client, "revolut.csv", REVOLUT)
    assert again.status_code == 200, again.text
    assert again.json()["imported"] == 0
    assert again.json()["skipped_duplicates"] == 7


def test_excel_422_sin_escribir(client, db, accounts):
    txs, batches = db.scalar(select(func.count(Transaction.id))), db.scalar(select(func.count(ImportBatch.id)))
    res = upload(client, "extracto.xlsx", b"PK\x03\x04" + b"\x00" * 64)
    assert res.status_code == 422
    assert res.json()["detail"].startswith("Fichero Excel recibido")
    assert db.scalar(select(func.count(Transaction.id))) == txs
    assert db.scalar(select(func.count(ImportBatch.id))) == batches


def test_accounts_ultimo_movimiento(client, db, accounts):
    assert upload(client, "revolut.csv", REVOLUT).status_code == 200
    last = db.scalar(select(func.max(Transaction.booked_at)).where(Transaction.account_id == accounts["revolut"].id))
    res = client.get("/accounts")
    assert res.status_code == 200, res.text
    by_name = {a["name"]: a["last_booked_at"] for a in res.json()}
    assert by_name["revolut"] == last.isoformat()
    assert by_name["imagin"] is None
