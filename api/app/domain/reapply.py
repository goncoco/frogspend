"""Reaplicar una regla a lo ya clasificado (§6.4, variante A) y deshacerlo en bloque.

Solo cuentan los movimientos clasificados en los que esta regla es la que ganaría hoy.
Las devoluciones, los Movimientos y los pagos a personas no se tocan nunca, y lo que ya
está en su categoría no cuenta. Una regla solo cambia la categoría: la división,
Excepcional y el título se quedan. Cada cambio es un evento con el `bulk_id` de la
operación, sin commit: lo hace el endpoint.
"""
import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain import categories
from app.domain.history import origins
from app.domain.snapshot import snapshot
from app.models import (
    Allocation, BulkChange, Category, ClassificationEvent, Rule, Transaction, TxStatus, TxType,
)
from app.pipeline.rules_engine import RuleDef, first_match
from app.pipeline.run import active_defs, rule_fields, winner


class ReapplyError(Exception):
    pass


@dataclass
class Groups:
    by_rule: list[Transaction] = field(default_factory=list)
    manual: list[Transaction] = field(default_factory=list)
    never: int = 0
    other_sign: int = 0  # con su concepto pero del otro signo: un ingreso en una regla de gasto
    same: int = 0
    other: int = 0


def groups(db: Session, rule: Rule) -> Groups:
    category = db.get(Category, rule.category_id)
    if not rule.active or not category.active:
        raise ReapplyError("Actívala para reaplicarla")
    single = [RuleDef(id=rule.id, priority=rule.priority, matcher=rule.matcher, category_id=rule.category_id,
                      amount=rule.amount)]
    defs = active_defs(db)
    txs = [t for t in db.scalars(select(Transaction).where(Transaction.status == TxStatus.classified))
           if first_match(single, rule_fields(t)) is not None]
    by_origin = origins(db, [t.id for t in txs])
    g = Groups()
    sign = TxType.expense if category.kind == TxType.expense else TxType.income
    for t in txs:
        person_only = t.category_id is None and t.type != TxType.transfer
        if t.is_refund or t.type == TxType.transfer or person_only:
            g.never += 1
        elif t.type != sign:
            g.other_sign += 1
        elif (w := winner(defs, t)) is None or w.id != rule.id:
            g.other += 1
        elif t.category_id == rule.category_id:
            g.same += 1
        elif by_origin[t.id].startswith("rule:"):
            g.by_rule.append(t)
        else:
            g.manual.append(t)
    return g


def apply(db: Session, rule: Rule, include_manual: bool) -> tuple[BulkChange, int]:
    g = groups(db, rule)
    targets = g.by_rule + (g.manual if include_manual else [])
    if not targets:
        raise ReapplyError("No cambiaría ninguno")
    bulk = BulkChange(kind="reapply", rule_id=rule.id, include_manual=include_manual)
    db.add(bulk)
    db.flush()
    for t in targets:
        allocations = db.scalars(select(Allocation).where(Allocation.transaction_id == t.id)).all()
        before = snapshot(t, allocations)
        t.category_id = rule.category_id
        db.add(ClassificationEvent(transaction_id=t.id, actor=f"rule:{rule.id}", before=before,
                                   after=snapshot(t, allocations), bulk_id=bulk.id))
    rule.hit_count += len(targets)
    db.flush()
    return bulk, len(targets)


def undo_bulk(db: Session, bulk: BulkChange) -> tuple[int, int]:
    """Devuelve cada movimiento a su categoría de antes, salvo los que cambiaron después.
    Si era desactivar una categoría, antes la reactiva y después devuelve sus reglas y apuntes."""
    if bulk.kind == "undo":
        raise ReapplyError("Eso es un deshacer")
    if db.scalar(select(BulkChange.id).where(BulkChange.reverts_bulk_id == bulk.id)) is not None:
        raise ReapplyError("Eso ya está deshecho")
    if bulk.kind == "deactivate":
        try:
            categories.reactivate(db, db.get(Category, bulk.category_id), for_undo=True)
        except categories.CategoryError as e:
            raise ReapplyError(str(e)) from e
    undo = BulkChange(kind="undo", rule_id=bulk.rule_id, reverts_bulk_id=bulk.id, category_id=bulk.category_id,
                      target_category_id=bulk.target_category_id)
    db.add(undo)
    db.flush()
    undone = skipped = 0
    for e in db.scalars(select(ClassificationEvent).where(ClassificationEvent.bulk_id == bulk.id)):
        last = db.scalars(select(ClassificationEvent).where(ClassificationEvent.transaction_id == e.transaction_id)
                          .order_by(ClassificationEvent.id.desc()).limit(1)).first()
        if last.id != e.id:
            skipped += 1
            continue
        t = db.get(Transaction, e.transaction_id)
        allocations = db.scalars(select(Allocation).where(Allocation.transaction_id == t.id)).all()
        before = snapshot(t, allocations)
        t.category_id = uuid.UUID(e.before["category_id"])  # Reaplicar solo toca clasificados con categoría
        db.add(ClassificationEvent(transaction_id=t.id, actor="user", before=before, after=snapshot(t, allocations),
                                   reverts_event_id=e.id, bulk_id=undo.id))
        undone += 1
    if bulk.kind == "deactivate":
        skipped += categories.undo_moves(db, bulk, undo)
    db.flush()
    return undone, skipped
