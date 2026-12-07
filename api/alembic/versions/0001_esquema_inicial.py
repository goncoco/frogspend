"""Esquema inicial (§4 de docs/finanzas-design.md)

Revision ID: 0001
Revises:
Create Date: 2026-08-05

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# create_type=False: los tipos se crean explícitamente abajo (tx_type se usa en dos tablas)
tx_type = postgresql.ENUM("expense", "income", "transfer", name="tx_type", create_type=False)
tx_status = postgresql.ENUM("booked", "pending", "reverted", name="tx_status", create_type=False)
classification_source = postgresql.ENUM("rule", "ai", "manual", name="classification_source", create_type=False)
review_status = postgresql.ENUM("auto", "pending_review", "reviewed", name="review_status", create_type=False)
debt_direction = postgresql.ENUM("owed_to_me", "i_owe", name="debt_direction", create_type=False)
debt_status = postgresql.ENUM("open", "settled", "written_off", name="debt_status", create_type=False)

ENUMS = [tx_type, tx_status, classification_source, review_status, debt_direction, debt_status]


def upgrade() -> None:
    bind = op.get_bind()
    for e in ENUMS:
        e.create(bind, checkfirst=True)

    op.create_table(
        "accounts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
        sa.Column("bank", sa.Text(), nullable=False),
        sa.Column("currency", sa.CHAR(3), nullable=False, server_default="EUR"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    op.create_table(
        "categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
        sa.Column("kind", tx_type, nullable=False),
        sa.Column("is_seed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )

    op.create_table(
        "import_batches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("file_name", sa.Text()),
        sa.Column("row_count", sa.Integer()),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    op.create_table(
        "transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("booked_at", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.CHAR(3), nullable=False, server_default="EUR"),
        sa.Column("amount_eur", sa.Numeric(12, 2), nullable=False),
        sa.Column("description_raw", sa.Text(), nullable=False),
        sa.Column("counterparty", sa.Text()),
        sa.Column("status", tx_status, nullable=False, server_default="booked"),
        sa.Column("type", tx_type, nullable=False),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("categories.id")),
        sa.Column("title", sa.Text()),
        sa.Column("note", sa.Text()),
        sa.Column("class_source", classification_source),
        sa.Column("review", review_status, nullable=False, server_default="pending_review"),
        sa.Column("transfer_group", postgresql.UUID(as_uuid=True)),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("transactions.id")),
        sa.Column(
            "tax_year",
            sa.Integer(),
            sa.Computed("(EXTRACT(YEAR FROM booked_at))::int", persisted=True),
            nullable=False,
        ),
        sa.Column("import_batch_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("import_batches.id")),
        sa.Column("external_id", sa.Text()),
        sa.Column("dedup_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_transactions_booked_at", "transactions", ["booked_at"])
    op.create_index("ix_transactions_category_id", "transactions", ["category_id"])
    op.create_index(
        "ix_transactions_pending_review",
        "transactions",
        ["review"],
        postgresql_where=sa.text("review = 'pending_review'"),
    )

    op.create_table(
        "tags",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
    )

    op.create_table(
        "transaction_tags",
        sa.Column(
            "transaction_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("transactions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "tag_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tags.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )

    op.create_table(
        "rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("matcher", postgresql.JSONB(), nullable=False),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("categories.id"), nullable=False),
        sa.Column("set_title", sa.Text()),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_from", postgresql.UUID(as_uuid=True), sa.ForeignKey("transactions.id")),
        sa.Column("hit_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    op.create_table(
        "debts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("direction", debt_direction, nullable=False),
        sa.Column("person", sa.Text(), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("concept", sa.Text()),
        sa.Column("incurred_at", sa.Date(), nullable=False),
        sa.Column("status", debt_status, nullable=False, server_default="open"),
        sa.Column("origin_tx", postgresql.UUID(as_uuid=True), sa.ForeignKey("transactions.id")),
        sa.Column("settlement_tx", postgresql.UUID(as_uuid=True), sa.ForeignKey("transactions.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )


def downgrade() -> None:
    for table in ["debts", "rules", "transaction_tags", "tags", "transactions", "import_batches", "categories", "accounts"]:
        op.drop_table(table)
    bind = op.get_bind()
    for e in ENUMS:
        e.drop(bind, checkfirst=True)
