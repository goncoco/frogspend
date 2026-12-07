"""GET /transactions/{id}/detail: la ficha con su línea de tiempo (§6.5)."""
import uuid

from sqlalchemy import select

from app.domain.snapshot import snapshot
from app.models import Allocation, Category, ClassificationEvent, ImportBatch, Rule
from app.pipeline.run import apply_rules
from tests import factories as f


def cat_id(db, name):
    return str(db.scalar(select(Category).where(Category.name == name)).id)


def imported(db, amount, description="BAR LA ESQUINA"):
    """Un movimiento como lo deja el import: con su lote y su evento inicial."""
    batch = ImportBatch(source="csv_revolut", file_name="revolut_nov.csv", row_count=1)
    db.add(batch)
    db.flush()
    t = f.tx(db, amount, description=description)
    t.import_batch_id = batch.id
    allocs = db.scalars(select(Allocation).where(Allocation.transaction_id == t.id)).all()
    db.add(ClassificationEvent(transaction_id=t.id, actor="import", before=None, after=snapshot(t, allocs)))
    db.flush()
    return t


def classify(client, t, category):
    res = client.post(f"/transactions/{t.id}/classify", json={"type": "expense", "category_id": category})
    assert res.status_code == 200, res.text


def test_ficha_linea_de_tiempo(client, db):
    t = imported(db, "-12.50")
    classify(client, t, cat_id(db, "Ocio"))
    assert client.post(f"/transactions/{t.id}/undo").status_code == 200
    classify(client, t, cat_id(db, "Comer fuera"))
    res = client.get(f"/transactions/{t.id}/detail")
    assert res.status_code == 200, res.text
    body = res.json()
    events = body["events"]
    assert [e["kind"] for e in events] == ["user", "undo", "user", "import"]
    assert events[0]["before"]["status"] == "pending"
    assert events[0]["after"]["category"] == "Comer fuera"
    assert events[1]["after"]["status"] == "pending"
    assert events[2]["after"]["category"] == "Ocio"
    assert events[3]["before"] is None
    assert events[3]["file_name"] == "revolut_nov.csv"
    assert events[0]["file_name"] is None
    tx = body["tx"]
    assert tx["state"]["category"] == "Comer fuera"
    assert tx["origin"]["actor"] == "user"
    assert tx["status"] == "classified" and tx["type"] == "expense"
    assert {"person_like", "person_hint", "transfer_group"} <= tx.keys()


def test_ficha_regla(client, db):
    t = imported(db, "-30.00", "MERCADONA AV DE LA PAZ")
    rule = Rule(priority=10, matcher={"field": "normalized", "op": "icontains", "value": "MERCADONA"},
                category_id=uuid.UUID(cat_id(db, "Super")))
    db.add(rule)
    db.flush()
    apply_rules(db, [t])
    events = client.get(f"/transactions/{t.id}/detail").json()["events"]
    assert events[0]["kind"] == "rule"
    assert events[0]["rule_value"] == "MERCADONA"


def test_ficha_bizum_propone_persona(client, db):
    t = imported(db, "20.00", "BIZUM DE JUAN GARCIA")
    tx = client.get(f"/transactions/{t.id}/detail").json()["tx"]
    assert tx["person_like"] is True


def test_ficha_404(client):
    res = client.get(f"/transactions/{uuid.uuid4()}/detail")
    assert res.status_code == 404
    assert res.json()["detail"] == "Ese movimiento no existe"
