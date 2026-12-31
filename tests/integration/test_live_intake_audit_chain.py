"""Real PostgreSQL concurrency, tamper & legacy tests for victim-intake audit chains.

Run explicitly:
    $env:RUN_LIVE_INTEGRATION="1"
    uv run pytest tests/integration/test_live_intake_audit_chain.py -v
"""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from apps.api.app.core.config import get_settings
from apps.api.app.modules.auth.models import UserRole
from apps.api.app.modules.auth.service import create_user
from apps.api.app.modules.intake.audit_verify import (
    verify_all_intake_audit_chains,
    verify_intake_audit_chain,
)
from apps.api.app.modules.intake.lifecycle import IntakeEventType
from apps.api.app.modules.intake.models import IntakeProcessingEvent
from apps.api.app.modules.intake.schemas import CreateIntakeRequest
from apps.api.app.modules.intake.service import _record_event, create_intake_draft
from apps.api.app.modules.investigations.schemas import CreateInvestigationRequest
from apps.api.app.modules.investigations.service import create_investigation
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_INTEGRATION") != "1",
    reason="Set RUN_LIVE_INTEGRATION=1 with live PostgreSQL running.",
)


@pytest.mark.asyncio
async def test_live_postgres_intake_audit_chain_concurrency_and_tamper() -> None:
    settings = get_settings()
    assert settings.database_url is not None
    engine = create_async_engine(settings.database_url.get_secret_value(), future=True)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    email = f"intake-chain-{uuid4().hex[:8]}@blocktrace.local"
    user_id: str | None = None
    inv_id: str | None = None
    intake_a_id: str | None = None
    intake_b_id: str | None = None

    try:
        async with factory() as seed:
            user = await create_user(
                seed,
                email=email,
                display_name="Intake Chain Tester",
                password=f"IntakeChain!{uuid4().hex}",
                role=UserRole.ADMIN,
            )
            inv = await create_investigation(
                seed,
                user,
                CreateInvestigationRequest(
                    title="Intake Chain Case",
                    description="Isolated PostgreSQL intake audit chain test.",
                    category="Fraud",
                ),
            )
            itk_a = await create_intake_draft(
                seed,
                user,
                CreateIntakeRequest(
                    investigation_id=inv.id,
                    incident_description="Intake chain test submission A.",
                ),
            )
            itk_b = await create_intake_draft(
                seed,
                user,
                CreateIntakeRequest(
                    investigation_id=inv.id,
                    incident_description="Intake chain test submission B.",
                ),
            )
            user_id, inv_id = user.id, inv.id
            intake_a_id, intake_b_id = itk_a.id, itk_b.id
            await seed.commit()

        # Concurrent writes to same intake + parallel writes to second intake
        async def append(intake_id: str, idx: int) -> None:
            async with factory() as sess:
                await _record_event(
                    sess,
                    intake_id=intake_id,
                    actor_id=user_id,  # type: ignore[arg-type]
                    event_type=IntakeEventType.DRAFT_UPDATED,
                    metadata={"worker": idx},
                )
                await sess.commit()

        await asyncio.gather(
            *[append(intake_a_id, i) for i in range(6)],
            *[append(intake_b_id, i) for i in range(3)],
        )

        # Rollback must not leave orphaned intake audit event
        async with factory() as rb:
            await _record_event(
                rb,
                intake_id=intake_a_id,
                actor_id=user_id,
                event_type=IntakeEventType.DRAFT_UPDATED,
                metadata={"rollback": True},
            )
            await rb.rollback()

        async with factory() as v_sess:
            rep_a = await verify_intake_audit_chain(v_sess, intake_a_id)
            assert rep_a.valid is True and rep_a.chained_event_count == 7
            rep_b = await verify_intake_audit_chain(v_sess, intake_b_id)
            assert rep_b.valid is True and rep_b.chained_event_count == 4
            assert all(r.valid for r in await verify_all_intake_audit_chains(v_sess))

        # Tamper metadata on chain_seq=2 -> verifier MUST detect!
        async with factory() as t_sess:
            await t_sess.execute(
                text(
                    "UPDATE intake_processing_events "
                    "SET metadata_json = '{\"tampered\": true}'::json "
                    "WHERE intake_id = :i AND chain_seq = 2"
                ),
                {"i": intake_a_id},
            )
            await t_sess.commit()

        async with factory() as v2:
            bad = await verify_intake_audit_chain(v2, intake_a_id)
            assert bad.valid is False and bad.failure_index == 2

        # Delete middle event on intake_b -> verifier MUST detect gap/link mismatch!
        async with factory() as d_sess:
            await d_sess.execute(
                text("DELETE FROM intake_processing_events WHERE intake_id = :i AND chain_seq = 1"),
                {"i": intake_b_id},
            )
            await d_sess.commit()

        async with factory() as v3:
            gap = await verify_intake_audit_chain(v3, intake_b_id)
            assert gap.valid is False

        # Legacy NULL row coexistence on intake_b
        async with factory() as leg:
            leg.add(
                IntakeProcessingEvent(
                    intake_id=intake_b_id,
                    actor_id=user_id,
                    event_type="LEGACY_PRE_0005",
                    metadata_json={"legacy": True},
                    chain_seq=None,
                    prev_hash=None,
                    event_hash=None,
                )
            )
            await leg.commit()

        async with factory() as v4:
            leg_rep = await verify_intake_audit_chain(v4, intake_b_id)
            assert leg_rep.legacy_unchained_count == 1
    finally:
        async with factory() as clean:
            for iid in (intake_a_id, intake_b_id):
                if iid:
                    await clean.execute(
                        text("DELETE FROM intake_processing_events WHERE intake_id = :i"),
                        {"i": iid},
                    )
                    await clean.execute(
                        text("DELETE FROM victim_intake_submissions WHERE id = :i"),
                        {"i": iid},
                    )
            if inv_id:
                await clean.execute(
                    text("DELETE FROM investigation_audit_events WHERE investigation_id = :i"),
                    {"i": inv_id},
                )
                await clean.execute(text("DELETE FROM investigations WHERE id = :i"), {"i": inv_id})
            if user_id:
                await clean.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
            await clean.commit()
        await engine.dispose()


@pytest.mark.asyncio
async def test_live_postgres_intake_checkpoint_cli_security(tmp_path: Path) -> None:
    """End-to-end CLI checkpoint tests for victim-intake audit chains against live PostgreSQL."""
    settings = get_settings()
    assert settings.database_url is not None
    engine = create_async_engine(settings.database_url.get_secret_value(), future=True)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    cli_script = str(
        Path(__file__).resolve().parent.parent.parent / "scripts" / "verify_audit_chains.py"
    )
    signing_secret = f"intake-cp-secret-{uuid4().hex}{uuid4().hex}"
    wrong_secret = f"wrong-cp-secret-{uuid4().hex}{uuid4().hex}"
    base_env = {
        **os.environ,
        "AUDIT_CHECKPOINT_SIGNING_KEY": signing_secret,
        "AUDIT_CHECKPOINT_KEY_ID": "intake-test-hmac-v1",
    }

    def run_cli(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603
            [sys.executable, cli_script, *args],
            capture_output=True,
            text=True,
            env=env if env is not None else base_env,
            check=False,
        )

    email = f"intake-cp-{uuid4().hex[:8]}@blocktrace.local"
    user_id: str | None = None
    inv_id: str | None = None
    intake_a_id: str | None = None
    intake_b_id: str | None = None
    intake_c_id: str | None = None

    cp_a = tmp_path / "intake_a_cp.json"
    cp_b = tmp_path / "intake_b_cp.json"
    cp_c = tmp_path / "intake_c_cp.json"
    cp_bad_sig = tmp_path / "intake_b_bad_sig.json"
    cp_malformed = tmp_path / "malformed.json"
    cp_missing_field = tmp_path / "missing_field.json"

    try:
        async with factory() as seed:
            user = await create_user(
                seed,
                email=email,
                display_name="Intake Checkpoint Tester",
                password=f"IntakeCp!{uuid4().hex}",
                role=UserRole.ADMIN,
            )
            inv = await create_investigation(
                seed,
                user,
                CreateInvestigationRequest(
                    title="Intake Checkpoint Case",
                    description="Isolated PostgreSQL intake checkpoint CLI security test.",
                    category="Fraud",
                ),
            )
            itk_a = await create_intake_draft(
                seed,
                user,
                CreateIntakeRequest(
                    investigation_id=inv.id,
                    incident_description="Checkpoint test submission A.",
                ),
            )
            itk_b = await create_intake_draft(
                seed,
                user,
                CreateIntakeRequest(
                    investigation_id=inv.id,
                    incident_description="Checkpoint test submission B.",
                ),
            )
            itk_c = await create_intake_draft(
                seed,
                user,
                CreateIntakeRequest(
                    investigation_id=inv.id,
                    incident_description="Checkpoint test submission C.",
                ),
            )
            user_id, inv_id = user.id, inv.id
            intake_a_id, intake_b_id, intake_c_id = itk_a.id, itk_b.id, itk_c.id

            # Append additional events so tail deletion leaves a non-empty valid prefix
            for iid in (intake_a_id, intake_b_id, intake_c_id):
                await _record_event(
                    seed,
                    intake_id=iid,
                    actor_id=user.id,
                    event_type=IntakeEventType.DRAFT_UPDATED,
                    metadata={"step": 1},
                )
                await _record_event(
                    seed,
                    intake_id=iid,
                    actor_id=user.id,
                    event_type=IntakeEventType.DRAFT_UPDATED,
                    metadata={"step": 2},
                )
            await seed.commit()

        # 0. Mutual exclusion & secret non-leakage sanity check
        mutex = run_cli("--investigation-id", inv_id, "--intake-id", intake_a_id)
        assert mutex.returncode == 1

        # 1. Export valid checkpoints for intake_a, intake_b, intake_c
        for iid, path in ((intake_a_id, cp_a), (intake_b_id, cp_b), (intake_c_id, cp_c)):
            res = run_cli("--intake-id", iid, "--export-checkpoint", str(path))
            assert res.returncode == 0, res.stdout + res.stderr
            assert "[EXPORTED]" in res.stdout
            assert signing_secret not in res.stdout
            assert signing_secret not in res.stderr

        # Verify scope binding in exported checkpoint JSON
        cp_a_data = json.loads(cp_a.read_text(encoding="utf-8"))
        assert cp_a_data["investigation_id"] == f"intake:{intake_a_id}"
        assert cp_a_data["event_count"] == 3
        assert cp_a_data["tip_seq"] == 2

        # 9. Overwrite protection: re-exporting to existing file MUST fail
        overwrite = run_cli("--intake-id", intake_a_id, "--export-checkpoint", str(cp_a))
        assert overwrite.returncode == 1
        assert "Refusing to overwrite" in overwrite.stdout

        # 2. Verify unchanged intake_a chain against its checkpoint
        ok_a = run_cli("--intake-id", intake_a_id, "--verify-checkpoint", str(cp_a))
        assert ok_a.returncode == 0, ok_a.stdout + ok_a.stderr
        assert "[CHECKPOINT VERIFIED]" in ok_a.stdout

        # Wrong signing key MUST fail
        wrong_env = {**base_env, "AUDIT_CHECKPOINT_SIGNING_KEY": wrong_secret}
        bad_key = run_cli(
            "--intake-id", intake_b_id, "--verify-checkpoint", str(cp_b), env=wrong_env
        )
        assert bad_key.returncode == 1
        assert wrong_secret not in bad_key.stdout + bad_key.stderr

        # Unknown key_id MUST fail
        unknown_key_env = {**base_env, "AUDIT_CHECKPOINT_KEY_ID": "different-key-v9"}
        bad_kid = run_cli(
            "--intake-id", intake_b_id, "--verify-checkpoint", str(cp_b), env=unknown_key_env
        )
        assert bad_kid.returncode == 1

        # 6. Modified checkpoint signature MUST fail
        bad_sig_data = dict(json.loads(cp_b.read_text(encoding="utf-8")))
        bad_sig_data["signature"] = "0" * 64
        cp_bad_sig.write_text(json.dumps(bad_sig_data), encoding="utf-8")
        res_bad_sig = run_cli("--intake-id", intake_b_id, "--verify-checkpoint", str(cp_bad_sig))
        assert res_bad_sig.returncode == 1
        assert "[CHECKPOINT FAILED]" in res_bad_sig.stdout

        # 7. Cross-intake swap: verify intake_b using intake_a's checkpoint MUST fail
        swap = run_cli("--intake-id", intake_b_id, "--verify-checkpoint", str(cp_a))
        assert swap.returncode == 1
        assert "scope mismatch" in swap.stdout.lower()

        # 10. Malformed JSON and missing required field MUST fail cleanly without leaking secrets
        cp_malformed.write_text("{not valid json", encoding="utf-8")
        res_mal = run_cli("--intake-id", intake_b_id, "--verify-checkpoint", str(cp_malformed))
        assert res_mal.returncode == 1
        assert signing_secret not in res_mal.stdout + res_mal.stderr

        incomplete_data = dict(cp_a_data)
        incomplete_data.pop("tip_hash")
        cp_missing_field.write_text(json.dumps(incomplete_data), encoding="utf-8")
        res_miss = run_cli("--intake-id", intake_a_id, "--verify-checkpoint", str(cp_missing_field))
        assert res_miss.returncode == 1
        assert signing_secret not in res_miss.stdout + res_miss.stderr

        # 3. Delete final event (tail deletion) on intake_a:
        #    internal prefix stays valid, checkpoint verification MUST fail!
        async with factory() as d_tail:
            await d_tail.execute(
                text("DELETE FROM intake_processing_events WHERE intake_id = :i AND chain_seq = 2"),
                {"i": intake_a_id},
            )
            await d_tail.commit()

        internal_a = run_cli("--intake-id", intake_a_id)
        assert internal_a.returncode == 0
        tail_cp_check = run_cli("--intake-id", intake_a_id, "--verify-checkpoint", str(cp_a))
        assert tail_cp_check.returncode == 1
        assert "[CHECKPOINT FAILED]" in tail_cp_check.stdout

        # 4. Delete ALL events of intake_a (entire-chain deletion):
        #    checkpoint verification MUST fail!
        async with factory() as d_all:
            await d_all.execute(
                text("DELETE FROM intake_processing_events WHERE intake_id = :i"),
                {"i": intake_a_id},
            )
            await d_all.commit()

        entire_del_check = run_cli("--intake-id", intake_a_id, "--verify-checkpoint", str(cp_a))
        assert entire_del_check.returncode == 1
        assert "[CHECKPOINT FAILED]" in entire_del_check.stdout

        # 5. Modify existing event on isolated intake_c -> both internal and checkpoint MUST fail!
        async with factory() as mod_c:
            await mod_c.execute(
                text(
                    "UPDATE intake_processing_events "
                    "SET metadata_json = '{\"tampered\": true}'::json "
                    "WHERE intake_id = :i AND chain_seq = 1"
                ),
                {"i": intake_c_id},
            )
            await mod_c.commit()

        internal_c = run_cli("--intake-id", intake_c_id)
        assert internal_c.returncode == 1
        cp_c_check = run_cli("--intake-id", intake_c_id, "--verify-checkpoint", str(cp_c))
        assert cp_c_check.returncode == 1
        assert "[INVALID CHAIN]" in cp_c_check.stdout

        # 8. Unaffected intake_b MUST still verify cleanly against its own checkpoint
        ok_b = run_cli("--intake-id", intake_b_id, "--verify-checkpoint", str(cp_b))
        assert ok_b.returncode == 0, ok_b.stdout + ok_b.stderr
        assert "[CHECKPOINT VERIFIED]" in ok_b.stdout
    finally:
        async with factory() as clean:
            for iid in (intake_a_id, intake_b_id, intake_c_id):
                if iid:
                    await clean.execute(
                        text("DELETE FROM intake_processing_events WHERE intake_id = :i"),
                        {"i": iid},
                    )
                    await clean.execute(
                        text("DELETE FROM victim_intake_submissions WHERE id = :i"),
                        {"i": iid},
                    )
            if inv_id:
                await clean.execute(
                    text("DELETE FROM investigation_audit_events WHERE investigation_id = :i"),
                    {"i": inv_id},
                )
                await clean.execute(text("DELETE FROM investigations WHERE id = :i"), {"i": inv_id})
            if user_id:
                await clean.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
            await clean.commit()
        await engine.dispose()
