"""Isolated disposable PostgreSQL migration safety test (base -> 0003 -> 0004 -> 0005).

NEVER modifies the development database. Creates and drops a dedicated temp database.
"""

import os
import shutil
import subprocess
import sys
from urllib.parse import urlparse, urlunparse
from uuid import uuid4

import pytest
from apps.api.app.core.config import get_settings

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_INTEGRATION") != "1",
    reason="Set RUN_LIVE_INTEGRATION=1 with live PostgreSQL running.",
)


def test_isolated_alembic_upgrade_downgrade_and_legacy_preservation() -> None:
    settings = get_settings()
    assert settings.database_url is not None
    base_url = settings.database_url.get_secret_value()
    parsed = urlparse(base_url)
    tmp_db = f"_blocktrace_mig_test_{uuid4().hex[:8]}"
    tmp_url = urlunparse(parsed._replace(path=f"/{tmp_db}"))
    mig_env = {**os.environ, "DATABASE_URL": tmp_url}

    docker_bin = shutil.which("docker")
    assert docker_bin is not None, "docker executable not found on PATH"

    def _psql(db: str, sql: str) -> str:
        res = subprocess.run(  # noqa: S603
            [
                docker_bin,
                "exec",
                "blocktrace-ai-local-postgres-1",
                "psql",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                "blocktrace",
                "-d",
                db,
                "-tAc",
                sql,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout.strip()

    def _alembic(*args: str) -> None:
        subprocess.run(  # noqa: S603
            [sys.executable, "-m", "alembic", "-c", "apps/api/alembic.ini", *args],
            env=mig_env,
            capture_output=True,
            text=True,
            check=True,
        )

    _psql("postgres", f"CREATE DATABASE {tmp_db};")
    try:
        # 1. Fresh DB upgrade to 0003
        _alembic("upgrade", "0003_create_victim_intake")
        assert _psql(tmp_db, "SELECT version_num FROM alembic_version;") == (
            "0003_create_victim_intake"
        )

        # 2. Seed legacy user, investigation, and pre-0004 audit row
        _psql(
            tmp_db,
            "INSERT INTO users (id, email, display_name, password_hash, status, role, "
            "created_at, updated_at) VALUES "
            "('u1', 'leg@bt.local', 'Legacy', 'hash', 'ACTIVE', 'ADMIN', now(), now());",
        )
        _psql(
            tmp_db,
            "INSERT INTO investigations (id, reference_id, title, description, category, "
            "severity, priority, status, created_by_id, version, created_at, updated_at) VALUES "
            "('i1', 'BT-LEG-1', 'Legacy Case', 'Desc', 'Fraud', 'MEDIUM', 'P3', 'OPEN', "
            "'u1', 1, now(), now());",
        )
        _psql(
            tmp_db,
            "INSERT INTO investigation_audit_events "
            "(id, investigation_id, actor_id, event_type, metadata_json, created_at) VALUES "
            "('e1', 'i1', 'u1', 'CREATED', '{}'::json, now());",
        )

        # 3. Upgrade 0003 -> 0004 -> 0005 -> 0006 (head) and verify legacy preservation
        _alembic("upgrade", "head")
        assert _psql(tmp_db, "SELECT version_num FROM alembic_version;") == (
            "0006_create_wallet_intelligence"
        )
        assert _psql(tmp_db, "SELECT count(*) FROM wallet_profiles;") == "0"
        assert _psql(tmp_db, "SELECT count(*) FROM investigation_audit_events;") == "1"
        assert _psql(tmp_db, "SELECT chain_seq IS NULL FROM investigation_audit_events;") == "t"

        # 4. Enforce unique (investigation_id, chain_seq) constraint
        _psql(
            tmp_db,
            "INSERT INTO investigation_audit_events "
            "(id, investigation_id, actor_id, event_type, metadata_json, created_at, "
            "chain_seq, prev_hash, event_hash) VALUES "
            "('c1', 'i1', 'u1', 'UPDATED', '{}'::json, now(), 0, "
            "repeat('0', 64), repeat('a', 64));",
        )
        dup_res = subprocess.run(  # noqa: S603
            [
                docker_bin,
                "exec",
                "blocktrace-ai-local-postgres-1",
                "psql",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                "blocktrace",
                "-d",
                tmp_db,
                "-c",
                "INSERT INTO investigation_audit_events "
                "(id, investigation_id, actor_id, event_type, metadata_json, created_at, "
                "chain_seq, prev_hash, event_hash) VALUES "
                "('c2', 'i1', 'u1', 'UPDATED', '{}'::json, now(), 0, "
                "repeat('0', 64), repeat('b', 64));",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert dup_res.returncode != 0 and "unique" in dup_res.stderr.lower()

        # 5. Downgrade 0006 -> 0005 -> 0004 -> 0003 preserves ALL rows (no deletion)
        _alembic("downgrade", "0003_create_victim_intake")
        assert _psql(tmp_db, "SELECT count(*) FROM investigation_audit_events;") == "2"

        # 6. Re-upgrade 0003 -> head succeeds cleanly
        _alembic("upgrade", "head")
        assert _psql(tmp_db, "SELECT version_num FROM alembic_version;") == (
            "0006_create_wallet_intelligence"
        )
    finally:
        _psql("postgres", f"DROP DATABASE IF EXISTS {tmp_db};")
