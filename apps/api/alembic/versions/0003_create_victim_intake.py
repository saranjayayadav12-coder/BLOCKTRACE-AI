"""Create victim intelligence intake tables.

Revision ID: 0003_create_victim_intake
Revises: 0002_create_investigations
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_create_victim_intake"
down_revision: str | None = "0002_create_investigations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "victim_intake_submissions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("reference_id", sa.String(length=32), nullable=False),
        sa.Column("investigation_id", sa.String(length=36), nullable=False),
        sa.Column("created_by_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("provenance_status", sa.String(length=24), nullable=False),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("reporter_name", sa.String(length=120), nullable=True),
        sa.Column("contact_email", sa.String(length=320), nullable=True),
        sa.Column("contact_phone", sa.String(length=40), nullable=True),
        sa.Column("preferred_contact_method", sa.String(length=40), nullable=True),
        sa.Column("country", sa.String(length=80), nullable=True),
        sa.Column("jurisdiction", sa.String(length=120), nullable=True),
        sa.Column("incident_description", sa.Text(), nullable=False),
        sa.Column("incident_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("communication_channel", sa.String(length=80), nullable=True),
        sa.Column("fraud_category", sa.String(length=120), nullable=True),
        sa.Column("reported_loss_amount", sa.Numeric(precision=20, scale=4), nullable=True),
        sa.Column("reported_loss_currency", sa.String(length=10), nullable=True),
        sa.Column("loss_confidence", sa.String(length=20), nullable=False),
        sa.Column("investigative_notes", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["investigation_id"], ["investigations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("reference_id", name="uq_victim_intake_reference_id"),
    )
    op.create_index(
        "ix_victim_intake_reference_id", "victim_intake_submissions", ["reference_id"], unique=True
    )
    op.create_index(
        "ix_victim_intake_investigation_id", "victim_intake_submissions", ["investigation_id"]
    )
    op.create_index("ix_victim_intake_status", "victim_intake_submissions", ["status"])
    op.create_index(
        "ix_intake_investigation_status",
        "victim_intake_submissions",
        ["investigation_id", "status"],
    )
    op.create_index(
        "ix_intake_status_created", "victim_intake_submissions", ["status", "created_at"]
    )

    op.create_table(
        "victim_reported_wallets",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("intake_id", sa.String(length=36), nullable=False),
        sa.Column("network", sa.String(length=32), nullable=False),
        sa.Column("reported_address", sa.String(length=160), nullable=False),
        sa.Column("normalized_address", sa.String(length=160), nullable=True),
        sa.Column("wallet_role", sa.String(length=20), nullable=False),
        sa.Column("reported_exchange_name", sa.String(length=120), nullable=True),
        sa.Column("label_notes", sa.String(length=500), nullable=True),
        sa.Column("verification_status", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["intake_id"], ["victim_intake_submissions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reported_wallets_intake_id", "victim_reported_wallets", ["intake_id"])
    op.create_index("ix_reported_wallets_network", "victim_reported_wallets", ["network"])
    op.create_index(
        "ix_reported_wallets_normalized", "victim_reported_wallets", ["normalized_address"]
    )

    op.create_table(
        "victim_reported_transactions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("intake_id", sa.String(length=36), nullable=False),
        sa.Column("network", sa.String(length=32), nullable=False),
        sa.Column("reported_tx_hash", sa.String(length=128), nullable=False),
        sa.Column("normalized_tx_hash", sa.String(length=128), nullable=True),
        sa.Column("token_identifier", sa.String(length=160), nullable=True),
        sa.Column("reported_asset_symbol", sa.String(length=32), nullable=True),
        sa.Column("reported_amount", sa.Numeric(precision=28, scale=8), nullable=True),
        sa.Column("reported_currency", sa.String(length=16), nullable=True),
        sa.Column("tx_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_status", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["intake_id"], ["victim_intake_submissions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reported_txs_intake_id", "victim_reported_transactions", ["intake_id"])
    op.create_index(
        "ix_reported_txs_normalized", "victim_reported_transactions", ["normalized_tx_hash"]
    )

    op.create_table(
        "victim_reported_indicators",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("intake_id", sa.String(length=36), nullable=False),
        sa.Column("indicator_type", sa.String(length=40), nullable=False),
        sa.Column("reported_value", sa.String(length=500), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("verification_status", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["intake_id"], ["victim_intake_submissions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reported_indicators_intake_id", "victim_reported_indicators", ["intake_id"])

    op.create_table(
        "intake_evidence_attachments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("intake_id", sa.String(length=36), nullable=False),
        sa.Column("object_key", sa.String(length=255), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256_digest", sa.String(length=64), nullable=False),
        sa.Column("uploaded_by_id", sa.String(length=36), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["intake_id"], ["victim_intake_submissions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["uploaded_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("object_key", name="uq_intake_evidence_object_key"),
    )
    op.create_index("ix_intake_evidence_intake_id", "intake_evidence_attachments", ["intake_id"])
    op.create_index("ix_intake_evidence_sha256", "intake_evidence_attachments", ["sha256_digest"])

    op.create_table(
        "intake_processing_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("intake_id", sa.String(length=36), nullable=False),
        sa.Column("actor_id", sa.String(length=36), nullable=True),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["intake_id"], ["victim_intake_submissions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_intake_events_intake_id", "intake_processing_events", ["intake_id"])
    op.create_index("ix_intake_events_created_at", "intake_processing_events", ["created_at"])


def downgrade() -> None:
    op.drop_table("intake_processing_events")
    op.drop_table("intake_evidence_attachments")
    op.drop_table("victim_reported_indicators")
    op.drop_table("victim_reported_transactions")
    op.drop_table("victim_reported_wallets")
    op.drop_table("victim_intake_submissions")
