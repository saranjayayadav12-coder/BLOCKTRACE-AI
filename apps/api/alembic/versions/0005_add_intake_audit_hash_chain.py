"""Add nullable cryptographic hash-chain columns to intake_processing_events.

Revision ID: 0005_add_intake_audit_hash_chain
Revises: 0004_add_audit_hash_chain
Create Date: 2026-12-31

Safety notes:
- Keeps victim-intake chains strictly separate from investigation chains.
- Adds nullable `chain_seq`, `prev_hash`, and `event_hash` columns so pre-existing
  legacy rows remain preserved untouched and explicitly distinguishable (`NULL`).
- Unique index on `(intake_id, chain_seq)` prevents concurrent forks while allowing
  multiple legacy NULL rows.
- Downgrade drops only the new index and columns; no intake audit rows are deleted.
  WARNING: Downgrading permanently discards historical chain metadata.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_add_intake_audit_hash_chain"
down_revision: str | None = "0004_add_audit_hash_chain"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "intake_processing_events",
        sa.Column("chain_seq", sa.Integer(), nullable=True),
    )
    op.add_column(
        "intake_processing_events",
        sa.Column("prev_hash", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "intake_processing_events",
        sa.Column("event_hash", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "uq_intake_processing_events_intake_seq",
        "intake_processing_events",
        ["intake_id", "chain_seq"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "uq_intake_processing_events_intake_seq",
        table_name="intake_processing_events",
    )
    op.drop_column("intake_processing_events", "event_hash")
    op.drop_column("intake_processing_events", "prev_hash")
    op.drop_column("intake_processing_events", "chain_seq")
