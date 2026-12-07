"""Orquestación del import (§5 y §6.4 de la spec v2).

Orden: parsear → huellas → periodos de canal → dedup (rellenando la hora que
falte) → persistir con asignación `mine` y evento "importado" → emparejar
traspasos (solo pista) → reglas del usuario. Nada más clasifica: lo que no cubre
una regla queda pendiente para la pantalla Clasificar.
"""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.snapshot import snapshot
from app.importing.base import ParsedRow, compute_dedup_hashes
from app.importing.detect import detect
from app.models import (
    Account,
    AccountChannelPeriod,
    Allocation,
    AllocationKind,
    Category,
    Channel,
    ClassificationEvent,
    ImportBatch,
    Rule,
    Transaction,
    TxStatus,
    TxType,
)
from app.pipeline import normalize
from app.pipeline.channels import Period, split_by_channel
from app.pipeline.rules_engine import RuleDef, by_specificity, first_match
from app.pipeline.transfers import TransferCandidate, is_transfer_candidate, match_transfers


def run_import(db: Session, content: bytes, file_name: str | None) -> dict:
    """Importa un fichero de export. Idempotente por dedup_hash."""
    source, account_name, parser = detect(content)
    rows: list[ParsedRow] = parser.parse(content)
    # La huella se calcula sobre el fichero entero, antes de filtrar, para que no dependa de los periodos
    compute_dedup_hashes(account_name, rows)
    rows_in_file = len(rows)

    account = db.scalar(select(Account).where(Account.name == account_name))
    if account is None:
        raise RuntimeError(f"Cuenta {account_name!r} no existe. Ejecuta el seed primero.")
    result = persist_rows(db, account, rows, source=source, file_name=file_name, channel=Channel.csv, rows_in_file=rows_in_file)
    db.commit()
    return result


def persist_rows(
    db: Session, account: Account, rows: list[ParsedRow], *, source: str, file_name: str | None,
    channel: Channel, rows_in_file: int,
) -> dict:
    """Guarda las filas de un canal (CSV o API) que caen en sus periodos. No hace commit.

    En la API, además de la huella, un movimiento ya guardado se reconoce por su
    `external_id` (entry_reference): dos pasadas que se solapan no duplican nada.
    """
    periods = [
        Period(p.channel.value, p.valid_from, p.valid_to)
        for p in db.scalars(select(AccountChannelPeriod).where(AccountChannelPeriod.account_id == account.id))
    ]
    rows, skipped_other_channel = split_by_channel(rows, periods, channel.value)

    batch = ImportBatch(source=source, file_name=file_name, row_count=rows_in_file)
    db.add(batch)
    db.flush()

    existing = {
        t.dedup_hash: t
        for t in db.scalars(select(Transaction).where(Transaction.dedup_hash.in_([r.dedup_hash for r in rows])))
    }
    refs = [r.external_id for r in rows if r.external_id]
    known_refs = set(db.scalars(select(Transaction.external_id).where(
        Transaction.account_id == account.id, Transaction.external_id.in_(refs),
    ))) if refs else set()
    new_txs: list[Transaction] = []
    time_backfilled = 0
    for row in rows:
        if row.external_id:
            # También si se repite dentro de la misma respuesta del banco
            if row.external_id in known_refs:
                continue
            known_refs.add(row.external_id)
        old = existing.get(row.dedup_hash)
        if old is not None:
            # Solo se rellena lo que faltaba: nunca se toca la clasificación. Lo importado antes de la
            # fecha de pago (0008) guardaba la hora del cargo: con la fecha de pago llega también su hora
            if old.paid_on is None and row.paid_on is not None:
                old.paid_on = row.paid_on
                old.booked_time = row.booked_time or old.booked_time
                time_backfilled += 1
            elif old.booked_time is None and row.booked_time is not None:
                old.booked_time = row.booked_time
                time_backfilled += 1
            continue
        tx = Transaction(
            account_id=account.id,
            booked_at=row.booked_at,
            booked_time=row.booked_time,
            paid_on=row.paid_on,
            amount=row.amount,
            currency=row.currency,
            amount_eur=row.amount_eur,
            description_raw=row.description_raw,
            counterparty=row.counterparty or normalize.extract_counterparty(row.description_raw),
            bank_code=row.bank_code,
            type=TxType.expense if row.amount_eur < 0 else TxType.income,
            status=TxStatus.pending,
            is_exceptional=False,
            is_refund=False,
            title=normalize.clean_description(row.description_raw),
            import_batch_id=batch.id,
            external_id=row.external_id,
            dedup_hash=row.dedup_hash,
        )
        db.add(tx)
        new_txs.append(tx)
    db.flush()

    for tx in new_txs:
        mine = Allocation(transaction_id=tx.id, kind=AllocationKind.mine, amount=tx.amount_eur)
        db.add(mine)
        db.add(ClassificationEvent(transaction_id=tx.id, actor="import", before=None, after=snapshot(tx, [mine])))
    db.flush()

    transfers_paired = _pair_transfers(db, new_txs) if new_txs else 0
    by_rule = apply_rules(db, new_txs)
    db.flush()
    return {
        "batch_id": str(batch.id),
        "source": source,
        "rows_in_file": rows_in_file,
        "imported": len(new_txs),
        "skipped_duplicates": len(rows) - len(new_txs),
        "skipped_other_channel": skipped_other_channel,
        "time_backfilled": time_backfilled,
        "transfers_paired": transfers_paired,
        "by_rule": by_rule,
        "pending": sum(1 for t in new_txs if t.status == TxStatus.pending),
    }


def _pair_transfers(db: Session, new_txs: list[Transaction]) -> int:
    """Empareja traspasos entre cuentas propias. Solo rellena transfer_group: es una pista
    para resaltar Movimiento en la tarjeta, nunca cambia el tipo (nada decide solo)."""
    lo = min(t.booked_at for t in new_txs) - timedelta(days=3)
    hi = max(t.booked_at for t in new_txs) + timedelta(days=3)
    pool = [
        t
        for t in db.scalars(
            select(Transaction).where(Transaction.transfer_group.is_(None), Transaction.booked_at.between(lo, hi))
        )
        if is_transfer_candidate(t.description_raw)
    ]
    by_id = {t.id: t for t in pool}
    result = match_transfers(
        [TransferCandidate(id=t.id, account_id=t.account_id, booked_at=t.booked_at, amount_eur=t.amount_eur) for t in pool]
    )
    for neg_id, pos_id, group in result.matches:
        by_id[neg_id].transfer_group = group
        by_id[pos_id].transfer_group = group
    return len(result.matches)


def rule_fields(tx: Transaction) -> dict:
    """Campos sobre los que puede buscar una regla. `normalized` es el concepto limpio (§6.4),
    que no cambia aunque una regla le ponga otro título al movimiento."""
    return {
        "description_raw": tx.description_raw,
        "counterparty": tx.counterparty,
        "title": tx.title,
        "normalized": normalize.clean_description(tx.description_raw),
        "amount": tx.amount_eur,
    }


def active_defs(db: Session) -> list[RuleDef]:
    """Las reglas que pueden clasificar hoy: activas, con la categoría activa y ya ordenadas."""
    categories = {c.id: c for c in db.scalars(select(Category))}
    rules = db.scalars(select(Rule).where(Rule.active)).all()
    return by_specificity([
        RuleDef(id=r.id, priority=r.priority, matcher=r.matcher, category_id=r.category_id, set_title=r.set_title,
                amount=r.amount, kind=categories[r.category_id].kind)
        for r in rules if categories[r.category_id].active
    ])


def winner(defs: list[RuleDef], tx: Transaction) -> RuleDef | None:
    """La regla que clasificaría este movimiento si entrara hoy: la primera de su signo que encaja."""
    kind = TxType.expense if tx.amount_eur < 0 else TxType.income
    return first_match([d for d in defs if d.kind == kind], rule_fields(tx))


def apply_rules(db: Session, txs: list[Transaction]) -> int:
    """Aplica las reglas activas del usuario (§6.4). Cada movimiento clasificado deja su evento `rule:<id>`.

    Una regla solo aplica si su categoría está activa y es del signo del movimiento:
    una regla a Super nunca clasifica un ingreso.
    """
    defs = active_defs(db) if txs else []
    if not defs:
        return 0
    count = 0
    for tx in txs:
        if tx.status != TxStatus.pending:
            continue
        hit = winner(defs, tx)
        if hit is None:
            continue
        _classify_by_rule(db, tx, db.get(Rule, hit.id))
        count += 1
    db.flush()
    return count


def _classify_by_rule(db: Session, tx: Transaction, rule: Rule) -> None:
    """Clasifica un pendiente con una regla y deja su evento `rule:<id>`. Nunca divide ni marca nada más."""
    allocations = db.scalars(select(Allocation).where(Allocation.transaction_id == tx.id)).all()
    before = snapshot(tx, allocations)
    tx.category_id = rule.category_id
    tx.status = TxStatus.classified
    if rule.set_title:
        tx.title = rule.set_title
    db.add(ClassificationEvent(transaction_id=tx.id, actor=f"rule:{rule.id}", before=before, after=snapshot(tx, allocations)))
    rule.hit_count += 1


def pending_matches(db: Session, rule: Rule) -> list[Transaction]:
    """Pendientes que clasificaría esta regla: aquellos en los que es la que gana."""
    defs = active_defs(db)
    if not any(d.id == rule.id for d in defs):
        return []
    pending = db.scalars(select(Transaction).where(Transaction.status == TxStatus.pending)).all()
    return [t for t in pending if (w := winner(defs, t)) is not None and w.id == rule.id]


def apply_rule_to_pending(db: Session, rule: Rule) -> int:
    """Aplica una regla a los pendientes que encajan, solo cuando el usuario lo pide (§6.4, pieza C del paso 3).
    Lo ya clasificado no se toca: reaplicar sobre eso es de Ajustes > Reglas."""
    txs = pending_matches(db, rule)
    for tx in txs:
        _classify_by_rule(db, tx, rule)
    db.flush()
    return len(txs)
