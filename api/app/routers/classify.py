"""Escritura de clasificación desde la pantalla Clasificar (§6.3). Única ruta de escritura (regla 4)."""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.domain.classify import (
    ClassificationError, ClassifyIn, NothingToUndo, classify, resolve_persons, undo, validate,
)
from app.models import Category, Transaction
from app.pipeline.run import pending_matches

router = APIRouter()


def _get_tx(db: Session, tx_id: uuid.UUID) -> Transaction:
    tx = db.get(Transaction, tx_id)
    if tx is None:
        raise HTTPException(404, "Ese movimiento no existe")
    return tx


@router.post("/transactions/{tx_id}/classify")
def classify_tx(tx_id: uuid.UUID, body: ClassifyIn, db: Session = Depends(get_db)) -> dict:
    tx = _get_tx(db, tx_id)
    category = db.get(Category, body.category_id) if body.category_id else None
    if body.category_id and category is None:
        raise HTTPException(422, "Esa categoría no existe")
    try:
        validate(tx.amount_eur, body, category.kind if category else None, category.active if category else False)
        person_ids, created = resolve_persons(db, body)
        event, rule, learned = classify(db, tx, body, person_ids)
    except ClassificationError as e:
        db.rollback()
        raise HTTPException(422, str(e)) from e
    matches = len(pending_matches(db, rule)) if rule else 0
    db.commit()
    return {
        "event_id": event.id,
        "rule_id": str(rule.id) if rule else None,
        "rule_matches_pending": matches,
        "alias_learned": learned,
        "persons_created": [{"id": str(p.id), "name": p.name} for p in created],
    }


@router.post("/transactions/{tx_id}/undo")
def undo_tx(tx_id: uuid.UUID, db: Session = Depends(get_db)) -> dict:
    tx = _get_tx(db, tx_id)
    try:
        event = undo(db, tx)
    except NothingToUndo as e:
        raise HTTPException(409, str(e)) from e
    db.commit()
    return {"event_id": event.id}
