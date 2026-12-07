"""Modelos del esquema v2 (§11 de docs/superpowers/specs/2026-11-12-finanzas-v2-design.md).

Cualquier cambio de esquema pasa por Alembic (regla innegociable 1). Los
invariantes (Σ asignaciones = importe, historial append-only, máximo de
categorías de gasto activas, periodos de canal sin solapes) los protege la
propia BBDD; ver la migración 0002.
"""
import enum
import uuid
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    Text,
    Time,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, ENUM, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

MAX_EXPENSE_CATEGORIES = 12


class TxType(str, enum.Enum):
    expense = "expense"
    income = "income"
    transfer = "transfer"  # "Movimiento" en la UI: fuera de toda estadística


class TxStatus(str, enum.Enum):
    pending = "pending"
    classified = "classified"


class AllocationKind(str, enum.Enum):
    mine = "mine"
    owed = "owed"
    invited = "invited"
    person_payment = "person_payment"


class PersonEntryKind(str, enum.Enum):
    adjustment = "adjustment"  # Ajustar cuentas: no toca el gasto
    paid_for_me = "paid_for_me"  # Pagó por mí: gasto tuyo
    forgiven = "forgiven"  # Perdonar deuda: gasto tuyo
    treated = "treated"  # Me invita: resta del gasto


class Channel(str, enum.Enum):
    csv = "csv"
    api = "api"


def _enum(cls, name):
    # create_type=False: los tipos los crean las migraciones explícitamente
    return ENUM(cls, name=name, create_type=False, values_callable=lambda e: [m.value for m in e])


tx_type_enum = _enum(TxType, "tx_type")
tx_status_enum = _enum(TxStatus, "tx_class_status")
allocation_kind_enum = _enum(AllocationKind, "allocation_kind")
person_entry_kind_enum = _enum(PersonEntryKind, "person_entry_kind")
channel_enum = _enum(Channel, "channel")


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(Text, unique=True)  # 'imagin', 'revolut'
    bank: Mapped[str] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(CHAR(3), default="EUR", server_default="EUR")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(Text, unique=True)
    # Clave fija (0006): «otros» es Otros aunque se renombre. Una nueva: 'nueva-' y 8 hex.
    key: Mapped[str] = mapped_column(Text, unique=True, default=lambda: f"nueva-{uuid.uuid4().hex[:8]}")
    # Lo que elige el usuario (0006), de listas cerradas: nunca sale del nombre
    color: Mapped[str] = mapped_column(Text, default="gris", server_default="gris")
    icon: Mapped[str] = mapped_column(Text, default="otros", server_default="otros")
    kind: Mapped[TxType] = mapped_column(tx_type_enum)  # expense | income (no transfer)
    is_seed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    position: Mapped[int] = mapped_column(Integer)  # orden en la cuadrícula


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source: Mapped[str] = mapped_column(Text)  # 'csv_revolut' | 'csv_imagin' | 'enable_banking'
    file_name: Mapped[str | None] = mapped_column(Text)
    row_count: Mapped[int | None] = mapped_column(Integer)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"))
    booked_at: Mapped[date] = mapped_column(Date)
    booked_time: Mapped[time | None] = mapped_column(Time)  # solo para reconocer el movimiento (§5.5)
    # El día en que pagaste si el banco lo da aparte (0008); las cuentas siguen con booked_at
    paid_on: Mapped[date | None] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(CHAR(3), default="EUR", server_default="EUR")
    amount_eur: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    description_raw: Mapped[str] = mapped_column(Text)
    counterparty: Mapped[str | None] = mapped_column(Text)
    type: Mapped[TxType] = mapped_column(tx_type_enum)
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("categories.id"))
    status: Mapped[TxStatus] = mapped_column(tx_status_enum, default=TxStatus.pending, server_default="pending")
    is_exceptional: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_refund: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    title: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    transfer_group: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))  # pista, nunca decide
    tax_year: Mapped[int] = mapped_column(
        Integer, Computed("(EXTRACT(YEAR FROM booked_at))::int", persisted=True)
    )
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("import_batches.id"))
    external_id: Mapped[str | None] = mapped_column(Text)
    bank_code: Mapped[str | None] = mapped_column(Text)  # tipo del banco por la API (0007)
    dedup_hash: Mapped[str] = mapped_column(Text, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        Index("ix_transactions_booked_at", "booked_at"),
        Index("ix_transactions_category_id", "category_id"),
        Index("ix_transactions_pending", "booked_at", postgresql_where="status = 'pending'"),
    )


class Person(Base):
    __tablename__ = "persons"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(Text, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Allocation(Base):
    """Reparto de un movimiento. Σ amount = transactions.amount_eur (lo exige la BBDD)."""

    __tablename__ = "allocations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    transaction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("transactions.id"), index=True)
    kind: Mapped[AllocationKind] = mapped_column(allocation_kind_enum)
    person_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("persons.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))


class PersonEntry(Base):
    """Acciones de la ficha sin movimiento bancario (§7.3). Append-only: deshacer es otra
    entrada con reverts_entry_id e importe cambiado de signo (migración 0004)."""

    __tablename__ = "person_entries"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    person_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("persons.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))  # con signo
    kind: Mapped[PersonEntryKind] = mapped_column(person_entry_kind_enum)
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("transactions.id"))
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("categories.id"))
    date: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)
    reverts_entry_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("person_entries.id"), unique=True)
    bulk_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("bulk_changes.id"), index=True)  # al desactivar (0006)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PersonAlias(Base):
    """Cómo aparece una persona en el banco ("Juan García"). Solo sirve para proponerla."""

    __tablename__ = "person_aliases"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    person_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("persons.id"), index=True)
    alias: Mapped[str] = mapped_column(Text)
    alias_norm: Mapped[str] = mapped_column(Text, unique=True)  # normalize_name(alias)
    created_event_id: Mapped[int | None] = mapped_column(ForeignKey("classification_events.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ClassificationEvent(Base):
    """Historial append-only (§6.5): la BBDD rechaza UPDATE, DELETE y TRUNCATE."""

    __tablename__ = "classification_events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    transaction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("transactions.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    actor: Mapped[str] = mapped_column(Text)  # 'import' | 'user' | 'rule:<id>'
    before: Mapped[dict | None] = mapped_column(JSONB)
    after: Mapped[dict] = mapped_column(JSONB)
    reverts_event_id: Mapped[int | None] = mapped_column(ForeignKey("classification_events.id"))  # deshacer
    bulk_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("bulk_changes.id"), index=True)  # operación en bloque


class BulkChange(Base):
    """Una operación que cambia muchos movimientos de golpe (migración 0005). Append-only:
    deshacerla es otra fila `undo` con reverts_bulk_id."""

    __tablename__ = "bulk_changes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(Text)  # 'reapply' | 'undo' | 'deactivate' (0006)
    rule_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("rules.id"))
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("categories.id"))  # la desactivada
    target_category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("categories.id"))  # su destino
    rule_ids: Mapped[list[uuid.UUID] | None] = mapped_column(ARRAY(UUID(as_uuid=True)))  # reglas que se movieron
    include_manual: Mapped[bool | None] = mapped_column(Boolean)
    reverts_bulk_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("bulk_changes.id"), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AccountChannelPeriod(Base):
    """[valid_from, valid_to) → canal. NULL = sin límite por ese lado (§5.4)."""

    __tablename__ = "account_channel_periods"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"))
    channel: Mapped[Channel] = mapped_column(channel_enum)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)


class BankLink(Base):
    """El permiso del banco de una cuenta (0007). Sin la clave .pem el session_id no sirve de nada."""

    __tablename__ = "bank_links"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"), unique=True)
    session_id: Mapped[str] = mapped_column(Text)
    account_uid: Mapped[str] = mapped_column(Text)
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SyncRun(Base):
    """Una pasada del sync por cuenta y día (0007). Si falla, su motivo: limite, permiso, formato, red, paginas, hueco u otro."""

    __tablename__ = "sync_runs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"))
    run_date: Mapped[date] = mapped_column(Date)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ok: Mapped[bool] = mapped_column(Boolean)
    error: Mapped[str | None] = mapped_column(Text)
    imported: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    pending: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class Rule(Base):
    __tablename__ = "rules"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    priority: Mapped[int] = mapped_column(Integer)  # menor = antes
    matcher: Mapped[dict] = mapped_column(JSONB)  # {"field","op","value"}
    amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))  # importe exacto, con signo (0005)
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("categories.id"))
    set_title: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_from: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("transactions.id"))
    created_event_id: Mapped[int | None] = mapped_column(ForeignKey("classification_events.id"))
    hit_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
