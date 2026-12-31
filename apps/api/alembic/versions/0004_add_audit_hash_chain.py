"""Add nullable cryptographic hash-chain columns to investigation_audit_events.

Revision ID: 0004_add_audit_hash_chain
Revises: 0003_create_victim_intake
Create Date: 2026-12-31

Safety notes:
- Adds nullable `chain_seq`, `prev_hash`, and `event_hash` columns so pre-existing
  historical (legacy) audit rows are preserved untouched and remain explicitly
  distinguishable (`chain_seq IS NULL`).
- Unique index on `(investigation_id, chain_seq)` prevents concurrent forks or
  duplicate sequence numbers on chained events while permitting multiple legacy NULLs.
- Downgrade drops only the new index and columns; no audit rows are deleted.
  WARNING: Downgrading permanently discards historical `chain_seq`, `prev_hash`,
  and `event_hash` metadata. Export verified audit proofs and checkpoints before
  running downgrade in any environment with retained forensic records.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_add_audit_hash_chain"
down_revision: str | None = "0003_create_victim_intake"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "investigation_audit_events",
        sa.Column("chain_seq", sa.Integer(), nullable=True),
    )
    op.add_column(
        "investigation_audit_events",
        sa.Column("prev_hash", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "investigation_audit_events",
        sa.Column("event_hash", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "uq_investigation_audit_events_inv_seq",
        "investigation_audit_events",
        ["investigation_id", "chain_seq"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "uq_investigation_audit_events_inv_seq",
        table_name="investigation_audit_events",
    )
    op.drop_column("investigation_audit_events", "event_hash")
    op.drop_column("investigation_audit_events", "prev_hash")
    op.drop_column("investigation_audit_events", "chain_seq")
