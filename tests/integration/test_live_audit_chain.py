"""Real PostgreSQL concurrency, rollback, legacy coexistence & tamper tests for audit chains.

Run explicitly:
    $env:RUN_LIVE_INTEGRATION="1"; uv run pytest tests/integration/test_live_audit_chain.py -v
"""

import asyncio
import os
import sys
from uuid import uuid4

import pytest
from apps.api.app.core.config import get_settings
from apps.api.app.modules.auth.models import UserRole
from apps.api.app.modules.auth.service import create_user
from apps.api.app.modules.investigations.audit_verify import (
    verify_all_investigation_audit_chains,
    verify_investigation_audit_chain,
)
from apps.api.app.modules.investigations.lifecycle import InvestigationEventType
from apps.api.app.modules.investigations.models import InvestigationAuditEvent
from apps.api.app.modules.investigations.schemas import CreateInvestigationRequest
from apps.api.app.modules.investigations.service import _record_event, create_investigation
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_INTEGRATION") != "1",
    reason="Set RUN_LIVE_INTEGRATION=1 with live PostgreSQL running.",
)


@pytest.mark.asyncio
async def test_live_postgres_audit_chain_concurrency_rollback_and_tamper() -> None:
    settings = get_settings()
    assert settings.database_url is not None
    engine = create_async_engine(settings.database_url.get_secret_value(), future=True)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    email = f"chain-audit-{uuid4().hex[:8]}@blocktrace.local"
    inv_a_id: str | None = None
    inv_b_id: str | None = None
    user_id: str | None = None

    try:
        async with factory() as seed:
            user = await create_user(
                seed,
                email=email,
                display_name="Chain Tester",
                password=f"ChainTest!{uuid4().hex}",
                role=UserRole.ADMIN,
            )
            inv_a = await create_investigation(
                seed,
                user,
                CreateInvestigationRequest(
                    title="Audit Chain Test A",
                    description="Isolated PostgreSQL concurrency test A.",
                    category="Fraud",
                ),
            )
            inv_b = await create_investigation(
                seed,
                user,
                CreateInvestigationRequest(
                    title="Audit Chain Test B",
                    description="Isolated PostgreSQL concurrency test B.",
                    category="Fraud",
                ),
            )
            user_id = user.id
            inv_a_id = inv_a.id
            inv_b_id = inv_b.id
            await seed.commit()

        # 1. Insert 8 concurrent audit events to SAME investigation (must serialize cleanly!)
        async def append_one(inv_id: str, idx: int) -> None:
            async with factory() as sess:
                await _record_event(
                    sess,
                    investigation_id=inv_id,
                    actor_id=user_id,  # type: ignore[arg-type]
                    event_type=InvestigationEventType.UPDATED,
                    metadata={"worker": idx},
                )
                await sess.commit()

        await asyncio.gather(
            *[append_one(inv_a_id, i) for i in range(8)],
            *[append_one(inv_b_id, i) for i in range(3)],
        )

        # 2. Rolled-back transaction must NOT leave an audit record
        async with factory() as rb_sess:
            await _record_event(
                rb_sess,
                investigation_id=inv_a_id,
                actor_id=user_id,
                event_type=InvestigationEventType.UPDATED,
                metadata={"should_rollback": True},
            )
            await rb_sess.rollback()

        # 3. Verify BOTH chains valid (A: 1 CREATED + 8 UPDATED = 9; B: 1 + 3 = 4)
        async with factory() as v_sess:
            rep_a = await verify_investigation_audit_chain(v_sess, inv_a_id)
            assert rep_a.valid is True, rep_a.reason
            assert rep_a.chained_event_count == 9
            assert rep_a.legacy_unchained_count == 0

            rep_b = await verify_investigation_audit_chain(v_sess, inv_b_id)
            assert rep_b.valid is True, rep_b.reason
            assert rep_b.chained_event_count == 4

            all_reps = await verify_all_investigation_audit_chains(v_sess)
            assert all(r.valid for r in all_reps)

        # 4. Tamper with ONE stored event payload -> verifier MUST detect invalidity!
        async with factory() as t_sess:
            await t_sess.execute(
                text(
                    "UPDATE investigation_audit_events "
                    "SET event_type = 'TAMPERED' "
                    "WHERE investigation_id = :inv_id AND chain_seq = 2"
                ),
                {"inv_id": inv_a_id},
            )
            await t_sess.commit()

        async with factory() as v2_sess:
            bad_rep = await verify_investigation_audit_chain(v2_sess, inv_a_id)
            assert bad_rep.valid is False
            assert bad_rep.failure_index == 2
            assert bad_rep.reason is not None and "mismatch" in bad_rep.reason.lower()

        # 5. Legacy NULL row coexistence check (on inv_b_id)
        async with factory() as leg_sess:
            leg_sess.add(
                InvestigationAuditEvent(
                    investigation_id=inv_b_id,
                    actor_id=user_id,
                    event_type="LEGACY_PRE_0004",
                    metadata_json={"legacy": True},
                    chain_seq=None,
                    prev_hash=None,
                    event_hash=None,
                )
            )
            await leg_sess.commit()

        async with factory() as v3_sess:
            leg_rep = await verify_investigation_audit_chain(v3_sess, inv_b_id)
            assert leg_rep.valid is True
            assert leg_rep.chained_event_count == 4
            assert leg_rep.legacy_unchained_count == 1

        # 6. External checkpoint detects final-event deletion / tail truncation
        from services.evidence.audit_chain import (
            ChainedAuditEvent,
            create_signed_checkpoint,
            verify_checkpoint,
        )

        cp_key = os.urandom(32)
        async with factory() as cp_sess:
            rows_b = (
                (
                    await cp_sess.execute(
                        text(
                            "SELECT id, investigation_id, event_type, actor_id, "
                            "metadata_json, created_at, chain_seq, prev_hash, event_hash "
                            "FROM investigation_audit_events "
                            "WHERE investigation_id = :i AND chain_seq IS NOT NULL "
                            "ORDER BY chain_seq ASC"
                        ),
                        {"i": inv_b_id},
                    )
                )
                .mappings()
                .all()
            )
            chained_b = [
                ChainedAuditEvent(
                    seq=int(r["chain_seq"]),
                    event_id=str(r["id"]),
                    investigation_id=str(r["investigation_id"]),
                    event_type=str(r["event_type"]),
                    actor_id=str(r["actor_id"]) if r["actor_id"] else None,
                    metadata=dict(r["metadata_json"] or {}),
                    created_at=r["created_at"].isoformat(),
                    prev_hash=str(r["prev_hash"]),
                    event_hash=str(r["event_hash"]),
                )
                for r in rows_b
            ]
            cp_b = create_signed_checkpoint(inv_b_id, chained_b, key_id="k1", secret_key=cp_key)
            # Delete FINAL event (tail truncation)
            await cp_sess.execute(
                text(
                    "DELETE FROM investigation_audit_events "
                    "WHERE investigation_id = :i AND chain_seq = 3"
                ),
                {"i": inv_b_id},
            )
            await cp_sess.commit()

        async with factory() as trunc_sess:
            # Without checkpoint, prefix still looks internally valid:
            trunc_rep = await verify_investigation_audit_chain(trunc_sess, inv_b_id)
            assert trunc_rep.valid is True and trunc_rep.chained_event_count == 3
            # WITH external checkpoint, truncation MUST fail!
            cp_ok, cp_msg = verify_checkpoint(
                cp_b,
                {"k1": cp_key},
                expected_tip_hash=trunc_rep.tip_hash,
                expected_event_count=trunc_rep.chained_event_count,
            )
            assert cp_ok is False and "tip hash" in cp_msg.lower()
    finally:
        async with factory() as clean:
            for iid in (inv_a_id, inv_b_id):
                if iid:
                    await clean.execute(
                        text("DELETE FROM investigation_audit_events WHERE investigation_id = :i"),
                        {"i": iid},
                    )
                    await clean.execute(
                        text("DELETE FROM investigations WHERE id = :i"),
                        {"i": iid},
                    )
            if user_id:
                await clean.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
            await clean.commit()
        await engine.dispose()


@pytest.mark.asyncio
async def test_live_cli_entire_chain_deletion_detection(tmp_path: object) -> None:
    import subprocess
    from pathlib import Path

    assert isinstance(tmp_path, Path)
    settings = get_settings()
    assert settings.database_url is not None
    engine = create_async_engine(settings.database_url.get_secret_value(), future=True)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    email = f"cp-cli-{uuid4().hex[:8]}@blocktrace.local"
    inv_a_id: str | None = None
    inv_b_id: str | None = None
    user_id: str | None = None
    cp_env = {
        **os.environ,
        "AUDIT_CHECKPOINT_SIGNING_KEY": uuid4().hex + uuid4().hex,
        "AUDIT_CHECKPOINT_KEY_ID": "test-k1",
    }

    def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603
            [sys.executable, "scripts/verify_audit_chains.py", *args],
            env=cp_env,
            capture_output=True,
            text=True,
            check=False,
        )

    try:
        async with factory() as seed:
            user = await create_user(
                seed,
                email=email,
                display_name="CP Tester",
                password=f"CpTest!{uuid4().hex}",
                role=UserRole.ADMIN,
            )
            inv_a = await create_investigation(
                seed,
                user,
                CreateInvestigationRequest(
                    title="Checkpoint Chain A",
                    description="Entire-chain deletion test A.",
                    category="Fraud",
                ),
            )
            inv_b = await create_investigation(
                seed,
                user,
                CreateInvestigationRequest(
                    title="Checkpoint Chain B",
                    description="Entire-chain deletion test B.",
                    category="Fraud",
                ),
            )
            user_id, inv_a_id, inv_b_id = user.id, inv_a.id, inv_b.id
            await seed.commit()

        cp_a = tmp_path / "cp_a.json"
        cp_b = tmp_path / "cp_b.json"

        # Export checkpoints via real CLI
        exp_a = _run_cli("--investigation-id", inv_a_id, "--export-checkpoint", str(cp_a))
        assert exp_a.returncode == 0, exp_a.stdout + exp_a.stderr

        # Refuse to overwrite existing checkpoint file
        dup_exp = _run_cli("--investigation-id", inv_a_id, "--export-checkpoint", str(cp_a))
        assert dup_exp.returncode == 1

        exp_b = _run_cli("--investigation-id", inv_b_id, "--export-checkpoint", str(cp_b))
        assert exp_b.returncode == 0, exp_b.stdout + exp_b.stderr

        # Delete EVERY audit event belonging to inv_a
        async with factory() as del_sess:
            await del_sess.execute(
                text("DELETE FROM investigation_audit_events WHERE investigation_id = :i"),
                {"i": inv_a_id},
            )
            await del_sess.commit()

        # Verify inv_a via CLI -> MUST exit 1 (missing chain detected!)
        ver_a = _run_cli("--investigation-id", inv_a_id, "--verify-checkpoint", str(cp_a))
        assert ver_a.returncode == 1, ver_a.stdout + ver_a.stderr

        # Verify inv_b via CLI -> MUST still exit 0
        ver_b = _run_cli("--investigation-id", inv_b_id, "--verify-checkpoint", str(cp_b))
        assert ver_b.returncode == 0, ver_b.stdout + ver_b.stderr
    finally:
        async with factory() as clean:
            for iid in (inv_a_id, inv_b_id):
                if iid:
                    await clean.execute(
                        text("DELETE FROM investigation_audit_events WHERE investigation_id = :i"),
                        {"i": iid},
                    )
                    await clean.execute(
                        text("DELETE FROM investigations WHERE id = :i"),
                        {"i": iid},
                    )
            if user_id:
                await clean.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
            await clean.commit()
        await engine.dispose()


@pytest.mark.asyncio
async def test_live_http_concurrent_updates_and_verified_api_status() -> None:
    import httpx
    from apps.api.app.main import create_app

    settings = get_settings()
    assert settings.database_url is not None
    engine = create_async_engine(settings.database_url.get_secret_value(), future=True)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    email = f"http-conc-{uuid4().hex[:8]}@blocktrace.local"
    password = f"HttpConc!{uuid4().hex}"
    user_id: str | None = None
    case_id: str | None = None

    try:
        async with factory() as seed:
            user = await create_user(
                seed,
                email=email,
                display_name="HTTP Concurrency Tester",
                password=password,
                role=UserRole.ADMIN,
            )
            user_id = user.id
            await seed.commit()

        app = create_app()
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client,
        ):
            login = await client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": password},
                headers={"Origin": "http://localhost:3000"},
            )
            assert login.status_code == 200
            hdrs = {
                "Origin": "http://localhost:3000",
                "X-CSRF-Token": client.cookies.get("bt_csrf") or "",
            }

            created = await client.post(
                "/api/v1/investigations",
                json={
                    "title": "HTTP Concurrency Case",
                    "description": "Testing concurrent PATCH and API chain_status.",
                    "category": "Fraud",
                },
                headers=hdrs,
            )
            assert created.status_code == 201
            case_id = created.json()["id"]
            assert created.json()["version"] == 1

            # 5 concurrent PATCH requests sharing version=1 -> 1 wins (200), 4 conflict (409)
            async def patch_attempt(idx: int) -> int:
                res = await client.patch(
                    f"/api/v1/investigations/{case_id}",
                    json={"title": f"HTTP Update {idx}", "version": 1},
                    headers=hdrs,
                )
                return res.status_code

            codes = await asyncio.gather(*[patch_attempt(i) for i in range(5)])
            assert codes.count(200) == 1, f"expected 1 winner, got {codes}"
            assert codes.count(409) == 4, f"expected 4 conflicts, got {codes}"

            audit_ok = await client.get(f"/api/v1/investigations/{case_id}/audit")
            assert audit_ok.status_code == 200
            evs = audit_ok.json()
            assert len(evs) == 2
            assert all(e["chain_status"] == "CHAINED_VERIFIED" for e in evs)
            assert sorted(e["chain_seq"] for e in evs) == [0, 1]

            # Tamper stored row via SQL -> API MUST immediately report INVALID!
            async with factory() as t_sess:
                await t_sess.execute(
                    text(
                        "UPDATE investigation_audit_events SET event_type = 'TAMPERED' "
                        "WHERE investigation_id = :i AND chain_seq = 1"
                    ),
                    {"i": case_id},
                )
                await t_sess.commit()

            audit_bad = await client.get(f"/api/v1/investigations/{case_id}/audit")
            assert audit_bad.status_code == 200
            bad_by_seq = {e["chain_seq"]: e["chain_status"] for e in audit_bad.json()}
            assert bad_by_seq[0] == "CHAINED_VERIFIED"
            assert bad_by_seq[1] == "INVALID"
    finally:
        async with factory() as clean:
            if case_id:
                await clean.execute(
                    text("DELETE FROM investigation_audit_events WHERE investigation_id = :i"),
                    {"i": case_id},
                )
                await clean.execute(
                    text("DELETE FROM investigations WHERE id = :i"),
                    {"i": case_id},
                )
            if user_id:
                await clean.execute(
                    text("DELETE FROM user_sessions WHERE user_id = :u"),
                    {"u": user_id},
                )
                await clean.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
            await clean.commit()
        await engine.dispose()
