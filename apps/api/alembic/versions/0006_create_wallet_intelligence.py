"""Create Phase 07 wallet and transaction intelligence tables.

Revision ID: 0006_create_wallet_intelligence
Revises: 0005_add_intake_audit_hash_chain
Create Date: 2026-12-31
"""

import sqlalchemy as sa

from alembic import op

revision = "0006_create_wallet_intelligence"
down_revision = "0005_add_intake_audit_hash_chain"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "wallet_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("network", sa.String(32), nullable=False),
        sa.Column("chain_model", sa.String(32), nullable=False),
        sa.Column("address_original", sa.String(128), nullable=False),
        sa.Column("address_normalized", sa.String(128), nullable=False),
        sa.Column("validation_status", sa.String(32), nullable=False),
        sa.Column("native_symbol", sa.String(16), nullable=False),
        sa.Column("balance_raw", sa.String(80), nullable=True),
        sa.Column("balance_decimal", sa.String(120), nullable=True),
        sa.Column("balance_status", sa.String(32), nullable=False),
        sa.Column("tx_count", sa.Integer(), nullable=True),
        sa.Column("incoming_tx_count", sa.Integer(), nullable=False),
        sa.Column("outgoing_tx_count", sa.Integer(), nullable=False),
        sa.Column("total_incoming_raw", sa.String(80), nullable=True),
        sa.Column("total_incoming_decimal", sa.String(120), nullable=True),
        sa.Column("total_outgoing_raw", sa.String(80), nullable=True),
        sa.Column("total_outgoing_decimal", sa.String(120), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("history_complete", sa.Boolean(), nullable=False),
        sa.Column("provider_name", sa.String(64), nullable=False),
        sa.Column("source_reference", sa.String(256), nullable=False),
        sa.Column("provenance_status", sa.String(32), nullable=False),
        sa.Column("limitations_json", sa.JSON(), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("network", "address_normalized", name="uq_wallet_profiles_net_addr"),
    )
    op.create_index(
        "ix_wallet_profiles_network_addr",
        "wallet_profiles",
        ["network", "address_normalized"],
    )

    op.create_table(
        "investigation_wallets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "investigation_id",
            sa.String(36),
            sa.ForeignKey("investigations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "wallet_profile_id",
            sa.String(36),
            sa.ForeignKey("wallet_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "intake_id",
            sa.String(36),
            sa.ForeignKey("victim_intake_submissions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "added_by_user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("role_label", sa.String(64), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "investigation_id",
            "wallet_profile_id",
            name="uq_investigation_wallets_inv_wallet",
        ),
    )
    op.create_index(
        "ix_investigation_wallets_inv",
        "investigation_wallets",
        ["investigation_id"],
    )

    op.create_table(
        "blockchain_transactions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("network", sa.String(32), nullable=False),
        sa.Column("chain_model", sa.String(32), nullable=False),
        sa.Column("tx_hash", sa.String(128), nullable=False),
        sa.Column("block_number", sa.BigInteger(), nullable=True),
        sa.Column("block_hash", sa.String(128), nullable=True),
        sa.Column("block_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
        sa.Column("confirmation_count", sa.Integer(), nullable=True),
        sa.Column("from_address", sa.String(128), nullable=True),
        sa.Column("to_address", sa.String(128), nullable=True),
        sa.Column("native_symbol", sa.String(16), nullable=False),
        sa.Column("value_raw", sa.String(80), nullable=True),
        sa.Column("value_decimal", sa.String(120), nullable=True),
        sa.Column("fee_raw", sa.String(80), nullable=True),
        sa.Column("fee_decimal", sa.String(120), nullable=True),
        sa.Column("gas_used", sa.BigInteger(), nullable=True),
        sa.Column("gas_price_raw", sa.String(80), nullable=True),
        sa.Column("nonce", sa.BigInteger(), nullable=True),
        sa.Column("receipt_status", sa.String(32), nullable=False),
        sa.Column("input_data_available", sa.Boolean(), nullable=True),
        sa.Column("inputs_json", sa.JSON(), nullable=False),
        sa.Column("outputs_json", sa.JSON(), nullable=False),
        sa.Column("provider_name", sa.String(64), nullable=False),
        sa.Column("source_reference", sa.String(256), nullable=False),
        sa.Column("provenance_status", sa.String(32), nullable=False),
        sa.Column("limitations_json", sa.JSON(), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("network", "tx_hash", name="uq_blockchain_tx_net_hash"),
    )
    op.create_index(
        "ix_blockchain_tx_net_block",
        "blockchain_transactions",
        ["network", "block_number"],
    )
    op.create_index(
        "ix_blockchain_tx_from_to",
        "blockchain_transactions",
        ["network", "from_address", "to_address"],
    )

    op.create_table(
        "token_transfers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "wallet_profile_id",
            sa.String(36),
            sa.ForeignKey("wallet_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("network", sa.String(32), nullable=False),
        sa.Column("tx_hash", sa.String(128), nullable=False),
        sa.Column("transfer_key", sa.String(128), nullable=False),
        sa.Column("token_contract_address", sa.String(128), nullable=True),
        sa.Column("token_symbol", sa.String(64), nullable=True),
        sa.Column("token_name", sa.String(128), nullable=True),
        sa.Column("token_decimals", sa.Integer(), nullable=True),
        sa.Column("metadata_verified", sa.Boolean(), nullable=False),
        sa.Column("from_address", sa.String(128), nullable=True),
        sa.Column("to_address", sa.String(128), nullable=True),
        sa.Column("amount_raw", sa.String(80), nullable=True),
        sa.Column("amount_decimal", sa.String(120), nullable=True),
        sa.Column("block_number", sa.BigInteger(), nullable=True),
        sa.Column("block_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("log_index", sa.Integer(), nullable=True),
        sa.Column("provider_name", sa.String(64), nullable=False),
        sa.Column("source_reference", sa.String(256), nullable=False),
        sa.Column("provenance_status", sa.String(32), nullable=False),
        sa.Column("limitations_json", sa.JSON(), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "network", "tx_hash", "transfer_key", name="uq_token_transfers_net_tx_key"
        ),
    )
    op.create_index(
        "ix_token_transfers_wallet_ts",
        "token_transfers",
        ["wallet_profile_id", "block_timestamp"],
    )
    op.create_index(
        "ix_token_transfers_contract",
        "token_transfers",
        ["network", "token_contract_address"],
    )

    op.create_table(
        "counterparty_relationships",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "wallet_profile_id",
            sa.String(36),
            sa.ForeignKey("wallet_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("network", sa.String(32), nullable=False),
        sa.Column("counterparty_address", sa.String(128), nullable=False),
        sa.Column("identity_status", sa.String(32), nullable=False),
        sa.Column("tx_count", sa.Integer(), nullable=False),
        sa.Column("incoming_count", sa.Integer(), nullable=False),
        sa.Column("outgoing_count", sa.Integer(), nullable=False),
        sa.Column("total_incoming_raw", sa.String(80), nullable=True),
        sa.Column("total_incoming_decimal", sa.String(120), nullable=True),
        sa.Column("total_outgoing_raw", sa.String(80), nullable=True),
        sa.Column("total_outgoing_decimal", sa.String(120), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("related_tx_hashes_json", sa.JSON(), nullable=False),
        sa.Column("provenance_status", sa.String(32), nullable=False),
        sa.Column("provider_name", sa.String(64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "wallet_profile_id",
            "counterparty_address",
            name="uq_counterparty_wallet_addr",
        ),
    )
    op.create_index(
        "ix_counterparty_wallet_txcount",
        "counterparty_relationships",
        ["wallet_profile_id", "tx_count"],
    )

    op.create_table(
        "wallet_activity_observations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "wallet_profile_id",
            sa.String(36),
            sa.ForeignKey("wallet_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("network", sa.String(32), nullable=False),
        sa.Column("observation_key", sa.String(200), nullable=False),
        sa.Column("event_type", sa.String(48), nullable=False),
        sa.Column("tx_hash", sa.String(128), nullable=True),
        sa.Column("counterparty_address", sa.String(128), nullable=True),
        sa.Column("direction", sa.String(16), nullable=False),
        sa.Column("asset_symbol", sa.String(64), nullable=True),
        sa.Column("amount_raw", sa.String(80), nullable=True),
        sa.Column("amount_decimal", sa.String(120), nullable=True),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
        sa.Column("block_number", sa.BigInteger(), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("provenance_status", sa.String(32), nullable=False),
        sa.Column("provider_name", sa.String(64), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "wallet_profile_id",
            "observation_key",
            name="uq_wallet_activity_obs_key",
        ),
    )
    op.create_index(
        "ix_wallet_activity_wallet_ts",
        "wallet_activity_observations",
        ["wallet_profile_id", "observed_at"],
    )

    op.create_table(
        "intelligence_indicators",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "wallet_profile_id",
            sa.String(36),
            sa.ForeignKey("wallet_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("network", sa.String(32), nullable=False),
        sa.Column("indicator_type", sa.String(64), nullable=False),
        sa.Column("window_key", sa.String(64), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("supporting_tx_hashes_json", sa.JSON(), nullable=False),
        sa.Column("observations_json", sa.JSON(), nullable=False),
        sa.Column("limitations_json", sa.JSON(), nullable=False),
        sa.Column("data_source", sa.String(64), nullable=False),
        sa.Column("provenance_status", sa.String(32), nullable=False),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "wallet_profile_id",
            "indicator_type",
            "window_key",
            name="uq_intel_indicator_wallet_type_win",
        ),
    )
    op.create_index("ix_intel_indicator_wallet", "intelligence_indicators", ["wallet_profile_id"])

    op.create_table(
        "provider_retrieval_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("network", sa.String(32), nullable=False),
        sa.Column("address_normalized", sa.String(128), nullable=False),
        sa.Column("operation", sa.String(64), nullable=False),
        sa.Column("provider_name", sa.String(64), nullable=False),
        sa.Column("provenance_status", sa.String(32), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("record_count", sa.Integer(), nullable=False),
        sa.Column("truncated", sa.Boolean(), nullable=False),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_provider_retrieval_net_addr",
        "provider_retrieval_logs",
        ["network", "address_normalized"],
    )


def downgrade() -> None:
    op.drop_index("ix_provider_retrieval_net_addr", table_name="provider_retrieval_logs")
    op.drop_table("provider_retrieval_logs")
    op.drop_index("ix_intel_indicator_wallet", table_name="intelligence_indicators")
    op.drop_table("intelligence_indicators")
    op.drop_index("ix_wallet_activity_wallet_ts", table_name="wallet_activity_observations")
    op.drop_table("wallet_activity_observations")
    op.drop_index("ix_counterparty_wallet_txcount", table_name="counterparty_relationships")
    op.drop_table("counterparty_relationships")
    op.drop_index("ix_token_transfers_contract", table_name="token_transfers")
    op.drop_index("ix_token_transfers_wallet_ts", table_name="token_transfers")
    op.drop_table("token_transfers")
    op.drop_index("ix_blockchain_tx_from_to", table_name="blockchain_transactions")
    op.drop_index("ix_blockchain_tx_net_block", table_name="blockchain_transactions")
    op.drop_table("blockchain_transactions")
    op.drop_index("ix_investigation_wallets_inv", table_name="investigation_wallets")
    op.drop_table("investigation_wallets")
    op.drop_index("ix_wallet_profiles_network_addr", table_name="wallet_profiles")
    op.drop_table("wallet_profiles")
