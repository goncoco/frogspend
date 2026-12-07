"""Clasificar desde la tarjeta (§6.1-6.4 y §7.1-7.2 de la spec v2).

`validate` y `split_mine` son puras: deciden qué combinaciones acepta la tarjeta y
cuánto queda para ti al dividir. `classify` escribe el cambio, sus asignaciones y su
evento en el historial, sin hacer commit: lo hace el endpoint.
"""
import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.people import match_person, normalize_name
from app.domain.rules import duplicate_message, exact_matcher
from app.domain.snapshot import snapshot
from app.pipeline.normalize import concept_of
from app.models import (
    Allocation, AllocationKind, ClassificationEvent, Person, PersonAlias, Rule, Transaction, TxStatus, TxType,
)


class AllocationIn(BaseModel):
    """Una fila de persona. El importe va en positivo; se guarda con el signo del movimiento."""

    kind: Literal["owed", "invited", "person_payment"]
    amount: Decimal
    person_id: uuid.UUID | None = None
    person_name: str | None = None  # persona nueva: se crea al guardar


class CardRule(BaseModel):
    """Crear regla desde la tarjeta: el concepto exacto del movimiento y, si se pide, su importe."""

    with_amount: bool = False


class ClassifyIn(BaseModel):
    type: TxType
    category_id: uuid.UUID | None = None
    is_exceptional: bool = False
    is_refund: bool = False
    rule: CardRule | None = None
    allocations: list[AllocationIn] = []


class ClassificationError(ValueError):
    pass


def _eur(x: Decimal) -> str:
    return f"{x:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def split_mine(amount: Decimal, body: ClassifyIn) -> Decimal:
    """Lo que queda para ti, con el signo del movimiento. Lanza ClassificationError."""
    rows = body.allocations
    if not rows:
        return amount
    if body.type == TxType.transfer:
        raise ClassificationError("Un Movimiento no se reparte con personas")
    if body.is_refund:
        raise ClassificationError("Una devolución no se reparte con personas")
    if body.rule is not None:
        raise ClassificationError("Una regla no puede repartir con personas")
    seen: set[str] = set()
    for r in rows:
        if r.amount <= 0 or r.amount.as_tuple().exponent < -2:
            raise ClassificationError("Cada persona va con un importe positivo, con céntimos como mucho")
        name = (r.person_name or "").strip()
        if (r.person_id is None) == (not name):
            raise ClassificationError("Cada fila necesita una persona")
        key = str(r.person_id) if r.person_id else normalize_name(name)
        if key in seen:
            raise ClassificationError("Una persona está dos veces")
        seen.add(key)
        if amount > 0 and r.kind != "person_payment":
            raise ClassificationError("En un ingreso las personas solo pueden pagarte")
    total, whole = sum(r.amount for r in rows), abs(amount)
    if total > whole:
        raise ClassificationError(
            f"Te pasas {_eur(total - whole)} €: la división suma {_eur(total)} € y el movimiento es de {_eur(whole)} €"
        )
    return amount - total if amount > 0 else amount + total


def validate(amount: Decimal, body: ClassifyIn, category_kind: TxType | None, category_active: bool) -> None:
    """Lanza ClassificationError con un mensaje que se enseña tal cual en la app."""
    mine = split_mine(amount, body)
    if body.type == TxType.transfer:
        if body.category_id is not None:
            raise ClassificationError("Un Movimiento no lleva categoría")
        if body.is_exceptional or body.is_refund:
            raise ClassificationError("Un Movimiento no puede ser Excepcional ni Reembolso")
        if body.rule is not None:
            raise ClassificationError("Una regla no puede marcar Movimiento")
        return

    if amount < 0 and body.type != TxType.expense:
        raise ClassificationError("Este movimiento es un gasto: elige una categoría de gasto o Movimiento")
    if amount > 0 and body.type != TxType.income:
        raise ClassificationError("Este movimiento es un ingreso: elige una categoría de ingreso o Movimiento")
    if body.is_exceptional and body.type != TxType.expense:
        raise ClassificationError("Solo un gasto puede ser Excepcional")
    if body.is_refund and body.type != TxType.income:
        raise ClassificationError("Solo un ingreso puede ser Reembolso")

    only_people = bool(body.allocations) and all(r.kind == "person_payment" for r in body.allocations)
    if body.category_id is None and mine == 0 and only_people:
        return  # un Bizum de o a una persona: ni gasto ni ingreso, no lleva categoría
    if body.category_id is None or category_kind is None:
        raise ClassificationError("Falta la categoría")
    expected = TxType.expense if body.type == TxType.expense or body.is_refund else TxType.income
    if category_kind != expected:
        if expected == TxType.expense:
            raise ClassificationError("Hace falta una categoría de gasto")
        raise ClassificationError("Hace falta una categoría de ingreso")
    if not category_active:
        raise ClassificationError("Esa categoría está desactivada")

    if body.rule is not None and body.is_refund:
        raise ClassificationError("Una regla no puede marcar Reembolso")


def resolve_persons(db: Session, body: ClassifyIn) -> tuple[list[uuid.UUID], list[Person]]:
    """Id de persona de cada fila, en orden. Las nuevas se crean aquí (sin commit)."""
    ids, created = [], []
    for r in body.allocations:
        if r.person_id is not None:
            if db.get(Person, r.person_id) is None:
                raise ClassificationError("Esa persona no existe")
            ids.append(r.person_id)
            continue
        name = " ".join(r.person_name.split())
        if db.scalar(select(Person).where(func.lower(Person.name) == name.lower())) is not None:
            raise ClassificationError(f"Ya hay una persona que se llama {name}")
        p = Person(name=name)
        db.add(p)
        db.flush()
        ids.append(p.id)
        created.append(p)
    return ids, created


def classify(
    db: Session, tx: Transaction, body: ClassifyIn, person_ids: list[uuid.UUID] | None = None
) -> tuple[ClassificationEvent, Rule | None, str | None]:
    """Aplica la clasificación del usuario y deja el evento `user`.

    Reescribe todas las asignaciones del movimiento: `mine` con lo que queda y una fila
    por persona (person_ids, de `resolve_persons`). Si trae `rule`, crea la regla exacta
    con el concepto del movimiento; si ya existe, lanza ClassificationError sin escribir nada.
    Si hay una sola persona y la contraparte no encaja con nadie, aprende su nombre del
    banco. Devuelve el evento, la regla y el nombre aprendido.
    """
    person_ids = person_ids or []
    concept = concept_of(tx.description_raw)
    rule_amount = tx.amount_eur if body.rule is not None and body.rule.with_amount else None
    if body.rule is not None and (msg := duplicate_message(db, concept, rule_amount)):
        raise ClassificationError(msg)
    current = db.scalars(select(Allocation).where(Allocation.transaction_id == tx.id)).all()
    before = snapshot(tx, current)
    for a in current:
        db.delete(a)
    mine = split_mine(tx.amount_eur, body)
    sign = 1 if tx.amount_eur > 0 else -1
    new = [Allocation(transaction_id=tx.id, kind=AllocationKind.mine, amount=mine)] if mine != 0 else []
    new += [
        Allocation(transaction_id=tx.id, kind=AllocationKind(r.kind), person_id=pid, amount=sign * r.amount)
        for r, pid in zip(body.allocations, person_ids)
    ]
    db.add_all(new)
    tx.type = body.type
    tx.category_id = body.category_id
    tx.is_exceptional = body.is_exceptional
    tx.is_refund = body.is_refund
    tx.status = TxStatus.classified
    db.flush()
    event = ClassificationEvent(transaction_id=tx.id, actor="user", before=before, after=snapshot(tx, new))
    db.add(event)
    db.flush()
    learned = _learn_alias(db, tx, set(person_ids), event)

    rule = None
    if body.rule is not None:
        priority = (db.scalar(select(func.max(Rule.priority))) or 0) + 10
        rule = Rule(
            priority=priority,
            matcher=exact_matcher(concept),
            amount=rule_amount,
            category_id=body.category_id,
            created_from=tx.id,
            created_event_id=event.id,
        )
        db.add(rule)
        db.flush()
    return event, rule, learned


def _learn_alias(db: Session, tx: Transaction, person_ids: set[uuid.UUID], event: ClassificationEvent) -> str | None:
    if len(person_ids) != 1 or not tx.counterparty:
        return None
    norm = normalize_name(tx.counterparty)
    aliases = [(a.person_id, a.alias_norm) for a in db.scalars(select(PersonAlias))]
    if not norm or match_person(aliases, tx.counterparty) is not None or any(n == norm for _, n in aliases):
        return None
    db.add(PersonAlias(person_id=person_ids.pop(), alias=tx.counterparty, alias_norm=norm, created_event_id=event.id))
    db.flush()
    return tx.counterparty


class NothingToUndo(Exception):
    pass


def undo(db: Session, tx: Transaction) -> ClassificationEvent:
    """Deshace la última clasificación del usuario con un evento nuevo que apunta al deshecho.

    Solo si el último evento del movimiento es suyo y no es ya un deshacer: si después
    pasó una regla, o ya se deshizo, no hay nada que deshacer. Restaura también las
    asignaciones del snapshot, para que valga igual cuando lleguen las divisiones.
    La regla creada en esa clasificación se borra si no ha clasificado nada, o se desactiva.
    """
    last = db.scalars(
        select(ClassificationEvent)
        .where(ClassificationEvent.transaction_id == tx.id)
        .order_by(ClassificationEvent.id.desc())
        .limit(1)
    ).first()
    # Un evento de una operación en bloque (desactivar una categoría) se deshace en bloque, no desde aquí
    if (last is None or last.actor != "user" or last.reverts_event_id is not None or last.before is None
            or last.bulk_id is not None):
        raise NothingToUndo("No hay nada que deshacer en este movimiento")

    current = db.scalars(select(Allocation).where(Allocation.transaction_id == tx.id)).all()
    before = snapshot(tx, current)
    target = last.before
    tx.type = TxType(target["type"])
    tx.category_id = uuid.UUID(target["category_id"]) if target["category_id"] else None
    tx.status = TxStatus(target["status"])
    tx.is_exceptional = target["is_exceptional"]
    tx.is_refund = target["is_refund"]
    for a in current:
        db.delete(a)
    restored = [
        Allocation(
            transaction_id=tx.id,
            kind=AllocationKind(a["kind"]),
            person_id=uuid.UUID(a["person_id"]) if a["person_id"] else None,
            amount=Decimal(a["amount"]),
        )
        for a in target["allocations"]
    ]
    db.add_all(restored)
    db.flush()

    event = ClassificationEvent(
        transaction_id=tx.id, actor="user", before=before, after=snapshot(tx, restored), reverts_event_id=last.id
    )
    db.add(event)
    for rule in db.scalars(select(Rule).where(Rule.created_event_id == last.id)):
        if rule.hit_count == 0:
            db.delete(rule)
        else:
            rule.active = False
    for alias in db.scalars(select(PersonAlias).where(PersonAlias.created_event_id == last.id)):
        db.delete(alias)
    db.flush()
    return event
