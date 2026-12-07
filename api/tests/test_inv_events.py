"""Invariante: historial de clasificación append-only (§6.5, regla 6)."""
from sqlalchemy import text

from app.models import ClassificationEvent
from tests import factories as f
from tests.dbutil import violates


def _event(db):
    t = f.tx(db, "-5.00")
    ev = ClassificationEvent(transaction_id=t.id, actor="user", before=None, after={"status": "pending"})
    db.add(ev)
    db.flush()
    return ev


def test_insertar_evento_pasa(db):
    _event(db)


def test_update_evento_falla(db):
    ev = _event(db)
    with violates(db, "append-only"):
        db.execute(text("UPDATE classification_events SET actor = 'import' WHERE id = :id"), {"id": ev.id})


def test_delete_evento_falla(db):
    ev = _event(db)
    with violates(db, "append-only"):
        db.execute(text("DELETE FROM classification_events WHERE id = :id"), {"id": ev.id})


def test_truncate_eventos_falla(db):
    _event(db)
    with violates(db, "append-only"):
        db.execute(text("TRUNCATE classification_events CASCADE"))
