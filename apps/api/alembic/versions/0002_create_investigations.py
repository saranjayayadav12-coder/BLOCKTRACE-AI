"""Create investigations and investigation_audit_events tables.

Revision ID: 0002_create_investigations
Revises: 0001_create_users_and_sessions
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_create_investigations"
down_revision: str | None = "0001_create_users_and_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "investigations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("reference_id", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("fraud_typology", sa.String(length=120), nullable=True),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("priority", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_by_id", sa.String(length=36), nullable=False),
        sa.Column("assigned_to_id", sa.String(length=36), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closure_reason", sa.Text(), nullable=True),
        sa.Column("victim_reference", sa.String(length=80), nullable=True),
        sa.Column("incident_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("incident_description", sa.Text(), nullable=True),
        sa.Column("reported_loss_amount", sa.Numeric(precision=20, scale=4), nullable=True),
        sa.Column("reported_loss_currency", sa.String(length=10), nullable=True),
        sa.Column("reporting_channel", sa.String(length=80), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["assigned_to_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("reference_id", name="uq_investigations_reference_id"),
    )
    op.create_index(
        "ix_investigations_reference_id", "investigations", ["reference_id"], unique=True
    )
    op.create_index("ix_investigations_title", "investigations", ["title"], unique=False)
    op.create_index("ix_investigations_category", "investigations", ["category"], unique=False)
    op.create_index("ix_investigations_severity", "investigations", ["severity"], unique=False)
    op.create_index("ix_investigations_priority", "investigations", ["priority"], unique=False)
    op.create_index("ix_investigations_status", "investigations", ["status"], unique=False)
    op.create_index(
        "ix_investigations_created_by_id", "investigations", ["created_by_id"], unique=False
    )
    op.create_index(
        "ix_investigations_assigned_to_id", "investigations", ["assigned_to_id"], unique=False
    )
    op.create_index("ix_investigations_created_at", "investigations", ["created_at"], unique=False)
    op.create_index(
        "ix_investigations_status_created", "investigations", ["status", "created_at"], unique=False
    )
    op.create_index(
        "ix_investigations_assigned_status",
        "investigations",
        ["assigned_to_id", "status"],
        unique=False,
    )

    op.create_table(
        "investigation_audit_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("investigation_id", sa.String(length=36), nullable=False),
        sa.Column("actor_id", sa.String(length=36), nullable=True),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["investigation_id"], ["investigations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_investigation_audit_events_investigation_id",
        "investigation_audit_events",
        ["investigation_id"],
        unique=False,
    )
    op.create_index(
        "ix_investigation_audit_events_actor_id",
        "investigation_audit_events",
        ["actor_id"],
        unique=False,
    )
    op.create_index(
        "ix_investigation_audit_events_event_type",
        "investigation_audit_events",
        ["event_type"],
        unique=False,
    )
    op.create_index(
        "ix_investigation_audit_events_created_at",
        "investigation_audit_events",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_investigation_audit_events_created_at", table_name="investigation_audit_events"
    )
    op.drop_index(
        "ix_investigation_audit_events_event_type", table_name="investigation_audit_events"
    )
    op.drop_index("ix_investigation_audit_events_actor_id", table_name="investigation_audit_events")
    op.drop_index(
        "ix_investigation_audit_events_investigation_id", table_name="investigation_audit_events"
    )
    op.drop_table("investigation_audit_events")

    op.drop_index("ix_investigations_assigned_status", table_name="investigations")
    op.drop_index("ix_investigations_status_created", table_name="investigations")
    op.drop_index("ix_investigations_created_at", table_name="investigations")
    op.drop_index("ix_investigations_assigned_to_id", table_name="investigations")
    op.drop_index("ix_investigations_created_by_id", table_name="investigations")
    op.drop_index("ix_investigations_status", table_name="investigations")
    op.drop_index("ix_investigations_priority", table_name="investigations")
    op.drop_index("ix_investigations_severity", table_name="investigations")
    op.drop_index("ix_investigations_category", table_name="investigations")
    op.drop_index("ix_investigations_title", table_name="investigations")
    op.drop_index("ix_investigations_reference_id", table_name="investigations")
    op.drop_table("investigations")
