"""v2: reset de clasificación, taxonomía nueva y esquema v2 (§11 de la spec v2)

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-12

Destruye a propósito la clasificación de la v1 (ADR reset-de-clasificacion).
No tiene downgrade: para volver atrás se restaura el dump de bin/backup-db.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

EXPENSE = ["Super", "Comer fuera", "Ocio", "Coche", "Transporte", "Piso",
           "Viajes", "Regalos", "Suscripciones", "Compras", "Salud", "Otros"]
INCOME = ["Nómina", "Alquiler", "Otros ingresos"]

tx_class_status = postgresql.ENUM("pending", "classified", name="tx_class_status", create_type=False)
allocation_kind = postgresql.ENUM("mine", "owed", "invited", "person_payment", name="allocation_kind", create_type=False)
person_entry_kind = postgresql.ENUM("cash_payment", "paid_for_me", "written_off", name="person_entry_kind", create_type=False)
channel = postgresql.ENUM("csv", "api", name="channel", create_type=False)

UUID = postgresql.UUID(as_uuid=True)


def _uuid_pk():
    return sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()"))


def _created_at():
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"))


def upgrade() -> None:
    bind = op.get_bind()
    for e in (tx_class_status, allocation_kind, person_entry_kind, channel):
        e.create(bind, checkfirst=True)

    # --- Fuera lo que la v2 no usa -------------------------------------------
    op.drop_table("transaction_tags")
    op.drop_table("tags")
    op.drop_table("debts")
    op.execute("DELETE FROM rules")

    # --- Reset de clasificación ----------------------------------------------
    op.execute("""
        UPDATE transactions
        SET category_id = NULL,
            type = CASE WHEN amount_eur < 0 THEN 'expense'::tx_type ELSE 'income'::tx_type END
    """)
    op.drop_index("ix_transactions_pending_review", table_name="transactions")
    for col in ("review", "class_source", "parent_id", "status"):
        op.drop_column("transactions", col)
    op.add_column("transactions", sa.Column("status", tx_class_status, nullable=False, server_default="pending"))
    op.add_column("transactions", sa.Column("booked_time", sa.Time()))
    op.add_column("transactions", sa.Column("is_exceptional", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("transactions", sa.Column("is_refund", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_transactions_pending", "transactions", ["booked_at"], postgresql_where=sa.text("status = 'pending'"))

    # --- Taxonomía §6.1 -------------------------------------------------------
    op.execute("DELETE FROM categories")
    op.add_column("categories", sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("categories", sa.Column("position", sa.Integer(), nullable=False))
    rows =[{"name": n, "kind": "expense", "position": i} for i, n in enumerate(EXPENSE, 1)]
    rows += [{"name": n, "kind": "income", "position": i} for i, n in enumerate(INCOME, 1)]
    for r in rows:
        op.execute(sa.text(
            "INSERT INTO categories (id, name, kind, is_seed, position) "
            "VALUES (gen_random_uuid(), :name, CAST(:kind AS tx_type), true, :position)"
        ).bindparams(**r))

    # --- Tablas nuevas --------------------------------------------------------
    op.create_table(
        "persons",
        _uuid_pk(),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
        _created_at(),
    )
    op.create_table(
        "allocations",
        _uuid_pk(),
        sa.Column("transaction_id", UUID, sa.ForeignKey("transactions.id"), nullable=False, index=True),
        sa.Column("kind", allocation_kind, nullable=False),
        sa.Column("person_id", UUID, sa.ForeignKey("persons.id")),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.CheckConstraint("(kind = 'mine') = (person_id IS NULL)", name="ck_allocation_person"),
    )
    op.create_table(
        "person_entries",
        _uuid_pk(),
        sa.Column("person_id", UUID, sa.ForeignKey("persons.id"), nullable=False, index=True),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("kind", person_entry_kind, nullable=False),
        sa.Column("transaction_id", UUID, sa.ForeignKey("transactions.id")),
        sa.Column("category_id", UUID, sa.ForeignKey("categories.id")),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("note", sa.Text()),
        _created_at(),
    )
    op.create_table(
        "classification_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("transaction_id", UUID, sa.ForeignKey("transactions.id"), nullable=False, index=True),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("actor", sa.Text(), nullable=False),
        sa.Column("before", postgresql.JSONB()),
        sa.Column("after", postgresql.JSONB(), nullable=False),
        sa.CheckConstraint("actor IN ('user', 'import') OR actor LIKE 'rule:%'", name="ck_event_actor"),
    )
    op.create_table(
        "account_channel_periods",
        _uuid_pk(),
        sa.Column("account_id", UUID, sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("channel", channel, nullable=False),
        sa.Column("valid_from", sa.Date()),
        sa.Column("valid_to", sa.Date()),
        sa.CheckConstraint("valid_from IS NULL OR valid_to IS NULL OR valid_from < valid_to",
                           name="ck_channel_period_range"),
    )
    # Una cuenta nunca tiene dos canales para el mismo día: es lo que impide duplicados entre CSV y API
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("""
        ALTER TABLE account_channel_periods ADD CONSTRAINT ex_channel_periods_overlap
            EXCLUDE USING gist (account_id WITH =, daterange(valid_from, valid_to, '[)') WITH &&)
    """)

    # --- Estado inicial de los movimientos existentes -------------------------
    op.execute("INSERT INTO allocations (transaction_id, kind, amount) SELECT id, 'mine', amount_eur FROM transactions")
    op.execute("""
        INSERT INTO classification_events (transaction_id, at, actor, before, after)
        SELECT id, created_at, 'import', NULL, jsonb_build_object(
            'type', type, 'category_id', NULL, 'status', 'pending',
            'is_exceptional', false, 'is_refund', false,
            'allocations', jsonb_build_array(jsonb_build_object('kind', 'mine', 'person_id', NULL, 'amount', amount_eur::text))
        )
        FROM transactions
    """)
    op.execute("INSERT INTO account_channel_periods (account_id, channel) SELECT id, 'csv' FROM accounts")

    for name in ("tx_status", "review_status", "classification_source", "debt_direction", "debt_status"):
        op.execute(f"DROP TYPE {name}")

    _invariant_allocations_sum()
    _invariant_events_append_only()
    _invariant_max_expense_categories()


def _invariant_events_append_only() -> None:
    op.execute("""
        CREATE FUNCTION reject_event_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'classification_events es append-only: % no permitido', TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END $$;

        CREATE TRIGGER events_append_only BEFORE UPDATE OR DELETE ON classification_events
            FOR EACH ROW EXECUTE FUNCTION reject_event_change();
        CREATE TRIGGER events_no_truncate BEFORE TRUNCATE ON classification_events
            FOR EACH STATEMENT EXECUTE FUNCTION reject_event_change();
    """)


def _invariant_max_expense_categories() -> None:
    """Diferido: desactivar una y activar otra en la misma operación (§6.1) tiene que poder hacerse."""
    op.execute("""
        CREATE FUNCTION check_max_expense_categories() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE n int;
        BEGIN
            SELECT count(*) INTO n FROM categories WHERE kind = 'expense' AND active;
            IF n > 12 THEN
                RAISE EXCEPTION 'Hay % categorías de gasto activas; el máximo es 12 categorías de gasto', n
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NULL;
        END $$;

        CREATE CONSTRAINT TRIGGER max_expense_categories AFTER INSERT OR UPDATE OF active, kind ON categories
            DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_max_expense_categories();
    """)


def _invariant_allocations_sum() -> None:
    """Σ allocations.amount = transactions.amount_eur, comprobado al hacer commit.

    Diferido porque el movimiento y sus asignaciones se escriben en la misma
    transacción, y una redistribución (dividir) toca varias filas.
    """
    op.execute("""
        CREATE FUNCTION assert_allocations_sum(tx_id uuid) RETURNS void LANGUAGE plpgsql AS $$
        DECLARE expected numeric; actual numeric;
        BEGIN
            SELECT amount_eur INTO expected FROM transactions WHERE id = tx_id;
            IF NOT FOUND THEN RETURN; END IF;
            SELECT coalesce(sum(amount), 0) INTO actual FROM allocations WHERE transaction_id = tx_id;
            IF actual <> expected THEN
                RAISE EXCEPTION 'Las asignaciones del movimiento % suman % y su importe es %', tx_id, actual, expected
                    USING ERRCODE = 'check_violation';
            END IF;
        END $$;

        CREATE FUNCTION check_allocations_sum() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_TABLE_NAME = 'transactions' THEN
                PERFORM assert_allocations_sum(NEW.id);
            ELSE
                IF TG_OP <> 'DELETE' THEN PERFORM assert_allocations_sum(NEW.transaction_id); END IF;
                IF TG_OP <> 'INSERT' THEN PERFORM assert_allocations_sum(OLD.transaction_id); END IF;
            END IF;
            RETURN NULL;
        END $$;

        CREATE CONSTRAINT TRIGGER allocations_sum AFTER INSERT OR UPDATE OR DELETE ON allocations
            DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_allocations_sum();
        CREATE CONSTRAINT TRIGGER transaction_allocations_sum AFTER INSERT OR UPDATE OF amount_eur ON transactions
            DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_allocations_sum();
    """)


def downgrade() -> None:
    raise RuntimeError("0002 no es reversible: restaura el dump de bin/backup-db")
