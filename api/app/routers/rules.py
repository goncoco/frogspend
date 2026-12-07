"""Ajustes › Reglas (§6.4): reglas por concepto exacto, con importe opcional.

Crear y editar nunca tocan movimientos: una regla vale para lo que entre a partir de
entonces. Aplicar a los pendientes y Reaplicar a lo clasificado son siempre a petición.
"""
import uuid
from collections import Counter, defaultdict
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.domain import reapply
from app.domain.categories import look
from app.domain.history import fold, origins
from app.domain.rules import duplicate_message, exact_matcher
from app.models import Allocation, BulkChange, Category, Rule, Transaction, TxStatus, TxType
from app.pipeline.normalize import concept_of
from app.pipeline.run import apply_rule_to_pending

router = APIRouter()


class RuleIn(BaseModel):
    concept: str
    amount: Decimal | None = None  # en positivo; se guarda con el signo de la categoría
    category_id: uuid.UUID


class RulePatch(BaseModel):
    concept: str | None = None
    amount: Decimal | None = None
    category_id: uuid.UUID | None = None
    active: bool | None = None


def _money(x: Decimal) -> str:
    return f"{abs(x):.2f}"


def _category(db: Session, category_id: uuid.UUID) -> Category:
    c = db.get(Category, category_id)
    if c is None:
        raise HTTPException(422, "Esa categoría no existe")
    if not c.active:
        raise HTTPException(422, "Esa categoría está desactivada")
    return c


def _signed(amount: Decimal | None, category: Category) -> Decimal | None:
    if amount is None:
        return None
    if amount <= 0 or amount.as_tuple().exponent < -2:
        raise HTTPException(422, "El importe va en positivo, con céntimos como mucho")
    return -amount if category.kind == TxType.expense else amount


def _concepts(db: Session) -> dict[str, list[Transaction]]:
    by: dict[str, list[Transaction]] = defaultdict(list)
    for t in db.scalars(select(Transaction).order_by(Transaction.booked_at, Transaction.created_at)):
        by[concept_of(t.description_raw)].append(t)
    return by


def _as_concept(text: str) -> str:
    """Un concepto que ya viene limpio (de /rules/concepts o de una regla): solo mayúsculas y
    espacios. No se vuelve a pasar por `concept_of`, que quitaría otro prefijo («COMPRA GAMER SL»)."""
    return " ".join(text.split()).upper()


def _check_concept(db: Session, concept: str) -> str:
    concept = _as_concept(concept)
    if concept not in _concepts(db):
        raise HTTPException(422, "Ningún movimiento tiene ese concepto")
    return concept


def _check_duplicate(db: Session, concept: str, amount: Decimal | None, exclude: uuid.UUID | None = None) -> None:
    if msg := duplicate_message(db, concept, amount, exclude):
        raise HTTPException(422, msg)


def _get(db: Session, rule_id: uuid.UUID) -> Rule:
    rule = db.get(Rule, rule_id)
    if rule is None:
        raise HTTPException(404, "Regla no existe")
    return rule


@router.get("/rules")
def list_rules(db: Session = Depends(get_db)) -> list[dict]:
    """Cada regla con cuántos movimientos tiene hoy: los clasificados cuyo origen es ella."""
    cats = {c.id: c for c in db.scalars(select(Category))}
    classified = db.scalars(select(Transaction.id).where(Transaction.status == TxStatus.classified)).all()
    count = Counter(origins(db, list(classified)).values())
    rules = sorted(db.scalars(select(Rule)), key=lambda r: (cats[r.category_id].kind.value, cats[r.category_id].position,
                                                            r.matcher.get("value", "").upper(), r.amount is not None))
    return [
        {
            "id": str(r.id),
            "concept": r.matcher.get("value"),
            "exact": r.matcher.get("op") == "iexact",
            "amount": _money(r.amount) if r.amount is not None else None,
            "category_id": str(r.category_id),
            "category": cats[r.category_id].name,
            "category_look": look(cats[r.category_id]),
            "active": r.active,
            "count": count[f"rule:{r.id}"],
        }
        for r in rules
    ]


@router.get("/rules/concepts")
def concepts(q: str | None = None, db: Session = Depends(get_db)) -> list[dict]:
    """Los conceptos de tus movimientos, para elegir uno al crear una regla sin escribirlo."""
    cats = {c.id: c for c in db.scalars(select(Category))}
    ruled = {r.matcher.get("value", "").upper() for r in db.scalars(select(Rule)) if r.matcher.get("op") == "iexact"}
    words = [fold(w) for w in (q or "").split()]
    out = []
    for concept, txs in _concepts(db).items():
        if not all(w in fold(concept) for w in words):
            continue
        last = next((t for t in reversed(txs) if t.status == TxStatus.classified and t.category_id), None)
        amount = Counter(t.amount_eur for t in txs).most_common(1)[0][0]
        out.append({"concept": concept, "count": len(txs), "amount": _money(amount),
                    "kind": "expense" if amount < 0 else "income",
                    "last_category": cats[last.category_id].name if last else None,
                    "last_category_look": look(cats[last.category_id]) if last else None, "has_rule": concept in ruled})
    out.sort(key=lambda x: (-x["count"], x["concept"]))
    return out[:30]


@router.get("/rules/fits")
def fits(concept: str, category_id: uuid.UUID, amount: Decimal | None = None, db: Session = Depends(get_db)) -> dict:
    """Cuántos movimientos (de cualquier estado) encajarían: «Encaja con N movimientos que ya tienes»."""
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(422, "Esa categoría no existe")
    expense = category.kind == TxType.expense
    target = _as_concept(concept)
    n = sum(
        1 for t in _concepts(db).get(target, [])
        if (t.amount_eur < 0) == expense and (amount is None or abs(t.amount_eur) == amount)
    )
    return {"count": n}


@router.post("/rules")
def create_rule(body: RuleIn, db: Session = Depends(get_db)) -> dict:
    category = _category(db, body.category_id)
    concept = _check_concept(db, body.concept)
    amount = _signed(body.amount, category)
    _check_duplicate(db, concept, amount)
    priority = (db.scalar(select(func.max(Rule.priority))) or 0) + 10
    rule = Rule(priority=priority, matcher=exact_matcher(concept), amount=amount, category_id=category.id)
    db.add(rule)
    db.commit()
    return {"id": str(rule.id)}


@router.patch("/rules/{rule_id}")
def patch_rule(rule_id: uuid.UUID, body: RulePatch, db: Session = Depends(get_db)) -> dict:
    """Cambia la regla, nunca los movimientos. `amount: null` explícito quita el importe."""
    rule = _get(db, rule_id)
    sent = body.model_fields_set
    # La hoja manda todos los campos: solo se valida y se reescribe lo que de verdad cambia. Así se
    # puede desactivar una regla con la categoría desactivada o una «contiene» antigua.
    old_category = db.get(Category, rule.category_id)
    new_category = body.category_id is not None and body.category_id != rule.category_id
    category = _category(db, body.category_id) if new_category else old_category
    old_concept = rule.matcher.get("value", "")
    new_concept = body.concept is not None and _as_concept(body.concept) != old_concept.upper()
    concept = _check_concept(db, body.concept) if new_concept else old_concept
    if "amount" in sent:
        amount = _signed(body.amount, category)
    elif rule.amount is not None and category.kind != old_category.kind:
        amount = -rule.amount  # cambia de signo con la categoría
    else:
        amount = rule.amount
    if new_concept or new_category or amount != rule.amount:
        exact = new_concept or rule.matcher.get("op") == "iexact"
        if exact:
            _check_duplicate(db, concept, amount, exclude=rule.id)
            rule.matcher = exact_matcher(concept)
        rule.amount = amount
        rule.category_id = category.id
    if body.active is not None:
        rule.active = body.active
    db.commit()
    return {"ok": True}


@router.post("/rules/{rule_id}/apply-pending")
def apply_pending(rule_id: uuid.UUID, db: Session = Depends(get_db)) -> dict:
    """Aplica la regla a los pendientes en los que gana. Solo a petición del usuario (nada decide solo)."""
    rule = _get(db, rule_id)
    if not rule.active:
        raise HTTPException(409, "Esa regla está desactivada")
    applied = apply_rule_to_pending(db, rule)
    db.commit()
    return {"applied": applied}


class ReapplyIn(BaseModel):
    include_manual: bool = False


@router.get("/rules/{rule_id}/reapply")
def reapply_preview(rule_id: uuid.UUID, db: Session = Depends(get_db)) -> dict:
    """Lo que cambiaría Reaplicar, sin tocar nada. POST /reapply usa la misma cuenta."""
    rule = _get(db, rule_id)
    try:
        g = reapply.groups(db, rule)
    except reapply.ReapplyError as e:
        raise HTTPException(409, str(e)) from e
    cats = {c.id: c.name for c in db.scalars(select(Category))}
    split = {a for (a,) in db.execute(
        select(Allocation.transaction_id).where(Allocation.transaction_id.in_([t.id for t in g.manual]),
                                                Allocation.person_id.is_not(None)))}
    return {
        "by_rule": len(g.by_rule),
        "by_category": [{"category": k, "count": n} for k, n in Counter(cats[t.category_id] for t in g.by_rule).most_common()],
        "manual": [{"id": str(t.id), "booked_at": t.booked_at.isoformat(), "category": cats[t.category_id],
                    "split": t.id in split} for t in sorted(g.manual, key=lambda t: t.booked_at, reverse=True)],
        "never": g.never,
        "other_sign": g.other_sign,
        "kind": db.get(Category, rule.category_id).kind.value,
        "same": g.same,
        "other": g.other,
    }


@router.post("/rules/{rule_id}/reapply")
def reapply_rule(rule_id: uuid.UUID, body: ReapplyIn, db: Session = Depends(get_db)) -> dict:
    rule = _get(db, rule_id)
    try:
        bulk, changed = reapply.apply(db, rule, body.include_manual)
    except reapply.ReapplyError as e:
        raise HTTPException(409, str(e)) from e
    db.commit()
    return {"bulk_id": str(bulk.id), "changed": changed}


@router.post("/bulk-changes/{bulk_id}/undo")
def undo_bulk(bulk_id: uuid.UUID, db: Session = Depends(get_db)) -> dict:
    """Deshacer en bloque: con eventos nuevos, y sin pisar lo que el usuario cambió después."""
    bulk = db.get(BulkChange, bulk_id)
    if bulk is None:
        raise HTTPException(404, "Esa operación no existe")
    try:
        undone, skipped = reapply.undo_bulk(db, bulk)
    except reapply.ReapplyError as e:
        raise HTTPException(409, str(e)) from e
    db.commit()
    return {"undone": undone, "skipped": skipped}
