"""Phase 07 RBAC, cross-investigation scope, intake validation & concurrency tests.

Run explicitly:
    $env:RUN_LIVE_INTEGRATION="1"
    uv run pytest tests/integration/test_live_intelligence_security.py -v
"""

import asyncio
import os
import sys
from uuid import uuid4

import pytest
from apps.api.app.core.config import get_settings
from apps.api.app.core.provenance import ChainNetwork
from apps.api.app.db.session import db_manager
from apps.api.app.main import create_app
from apps.api.app.modules.auth.models import UserRole
from apps.api.app.modules.auth.service import create_user
from apps.api.app.modules.intake.schemas import CreateIntakeRequest
from apps.api.app.modules.intake.service import create_intake_draft
from apps.api.app.modules.intelligence.schemas import LinkInvestigationWalletRequest
from apps.api.app.modules.intelligence.service import (
    link_wallet_to_investigation,
    sync_wallet_intelligence,
)
from apps.api.app.modules.investigations.audit_verify import verify_investigation_audit_chain
from apps.api.app.modules.investigations.schemas import CreateInvestigationRequest
from apps.api.app.modules.investigations.service import create_investigation
from fastapi.testclient import TestClient
from services.blockchain.registry import BlockchainProviderRegistry
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_INTEGRATION") != "1",
    reason="Set RUN_LIVE_INTEGRATION=1 with live PostgreSQL running.",
)

BTC_GENESIS_ADDR = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    csrf = resp.cookies.get("bt_csrf") or ""
    return {"X-CSRF-Token": csrf}


def test_phase07_http_rbac_and_intake_validation() -> None:
    settings = get_settings()
    assert settings.database_url is not None
    db_manager.initialize(settings)

    owner_email = f"p7-owner-{uuid4().hex[:8]}@blocktrace.local"
    other_email = f"p7-other-{uuid4().hex[:8]}@blocktrace.local"
    viewer_email = f"p7-viewer-{uuid4().hex[:8]}@blocktrace.local"
    pwd = f"Phase07Sec!{uuid4().hex}"

    user_ids: list[str] = []
    inv_ids: list[str] = []
    intake_ids: list[str] = []
    wallet_ids: list[str] = []

    async def seed() -> tuple[str, str, str]:
        engine = create_async_engine(settings.database_url.get_secret_value(), future=True)  # type: ignore[union-attr]
        factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        try:
            async with factory() as sess:
                owner = await create_user(
                    sess,
                    email=owner_email,
                    display_name="Owner",
                    password=pwd,
                    role=UserRole.INVESTIGATOR,
                )
                other = await create_user(
                    sess,
                    email=other_email,
                    display_name="Other",
                    password=pwd,
                    role=UserRole.INVESTIGATOR,
                )
                viewer = await create_user(
                    sess,
                    email=viewer_email,
                    display_name="Viewer",
                    password=pwd,
                    role=UserRole.VIEWER,
                )
                user_ids.extend([owner.id, other.id, viewer.id])

                inv_1 = await create_investigation(
                    sess,
                    owner,
                    CreateInvestigationRequest(
                        title="RBAC Case 1", description="Owner case.", category="Fraud"
                    ),
                )
                inv_2 = await create_investigation(
                    sess,
                    other,
                    CreateInvestigationRequest(
                        title="RBAC Case 2", description="Other case.", category="Fraud"
                    ),
                )
                inv_ids.extend([inv_1.id, inv_2.id])

                intake_2 = await create_intake_draft(
                    sess,
                    other,
                    CreateIntakeRequest(
                        investigation_id=inv_2.id,
                        incident_description="Belongs to investigation 2.",
                    ),
                )
                intake_ids.append(intake_2.id)
                await sess.commit()
                return inv_1.id, inv_2.id, intake_2.id
        finally:
            await engine.dispose()

    async def cleanup() -> None:
        engine = create_async_engine(settings.database_url.get_secret_value(), future=True)  # type: ignore[union-attr]
        factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        try:
            async with factory() as clean:
                for inv_id in inv_ids:
                    await clean.execute(
                        text("DELETE FROM investigation_wallets WHERE investigation_id = :i"),
                        {"i": inv_id},
                    )
                    await clean.execute(
                        text("DELETE FROM investigation_audit_events WHERE investigation_id = :i"),
                        {"i": inv_id},
                    )
                for intake_id in intake_ids:
                    await clean.execute(
                        text("DELETE FROM intake_processing_events WHERE intake_id = :i"),
                        {"i": intake_id},
                    )
                    await clean.execute(
                        text("DELETE FROM victim_intake_submissions WHERE id = :i"),
                        {"i": intake_id},
                    )
                for inv_id in inv_ids:
                    await clean.execute(
                        text("DELETE FROM investigations WHERE id = :i"), {"i": inv_id}
                    )
                for wid in wallet_ids:
                    await clean.execute(
                        text("DELETE FROM investigation_wallets WHERE wallet_profile_id = :w"),
                        {"w": wid},
                    )
                    await clean.execute(
                        text("DELETE FROM wallet_profiles WHERE id = :w"), {"w": wid}
                    )
                for uid in user_ids:
                    await clean.execute(
                        text("DELETE FROM user_sessions WHERE user_id = :u"), {"u": uid}
                    )
                    await clean.execute(text("DELETE FROM users WHERE id = :u"), {"u": uid})
                await clean.commit()
        finally:
            await engine.dispose()

    inv_1_id, inv_2_id, intake_2_id = asyncio.run(seed())
    try:
        app = create_app()
        # 1. Unauthenticated requests -> 401
        with TestClient(app) as anon:
            assert (
                anon.get(f"/api/v1/intelligence/wallets/bitcoin/{BTC_GENESIS_ADDR}").status_code
                == 401
            )
            assert anon.get(f"/api/v1/investigations/{inv_1_id}/wallets").status_code == 401
            assert (
                anon.post(
                    f"/api/v1/investigations/{inv_1_id}/wallets",
                    json={"network": "bitcoin", "address": BTC_GENESIS_ADDR},
                ).status_code
                == 401
            )

        # 2. VIEWER cannot link wallets (missing investigations:write) -> 403
        with TestClient(app) as viewer_client:
            headers = _login(viewer_client, viewer_email, pwd)
            res = viewer_client.post(
                f"/api/v1/investigations/{inv_1_id}/wallets",
                json={"network": "bitcoin", "address": BTC_GENESIS_ADDR},
                headers=headers,
            )
            assert res.status_code == 403

        # 3. Cross-investigation access denied for unrelated investigator -> 403
        with TestClient(app) as other_client:
            headers = _login(other_client, other_email, pwd)
            assert other_client.get(f"/api/v1/investigations/{inv_1_id}/wallets").status_code == 403
            res_post = other_client.post(
                f"/api/v1/investigations/{inv_1_id}/wallets",
                json={"network": "bitcoin", "address": BTC_GENESIS_ADDR},
                headers=headers,
            )
            assert res_post.status_code == 403

        # 4. Authorized owner: cross-case intake_id rejected -> 400; valid link -> 201
        with TestClient(app) as owner_client:
            headers = _login(owner_client, owner_email, pwd)
            bad_intake = owner_client.post(
                f"/api/v1/investigations/{inv_1_id}/wallets",
                json={
                    "network": "bitcoin",
                    "address": BTC_GENESIS_ADDR,
                    "intake_id": intake_2_id,
                },
                headers=headers,
            )
            assert bad_intake.status_code == 400

            good_link = owner_client.post(
                f"/api/v1/investigations/{inv_1_id}/wallets",
                json={"network": "bitcoin", "address": BTC_GENESIS_ADDR},
                headers=headers,
            )
            assert good_link.status_code == 201, good_link.text
            wallet_ids.append(good_link.json()["wallet_profile_id"])
            assert owner_client.get(f"/api/v1/investigations/{inv_1_id}/wallets").status_code == 200
    finally:
        asyncio.run(cleanup())


@pytest.mark.asyncio
async def test_phase07_concurrent_wallet_sync_and_link_idempotent() -> None:
    """Concurrent sync & link calls must not 500 or emit duplicate WALLET_LINKED events."""
    settings = get_settings()
    assert settings.database_url is not None
    registry = BlockchainProviderRegistry(settings)
    engine = create_async_engine(settings.database_url.get_secret_value(), future=True)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    email = f"p7-conc-{uuid4().hex[:8]}@blocktrace.local"
    user_id: str | None = None
    inv_id: str | None = None
    wallet_id: str | None = None

    try:
        async with factory() as seed:
            user = await create_user(
                seed,
                email=email,
                display_name="Conc Tester",
                password=f"Conc!{uuid4().hex}",
                role=UserRole.ADMIN,
            )
            inv = await create_investigation(
                seed,
                user,
                CreateInvestigationRequest(
                    title="Concurrency Case", description="Advisory lock test.", category="Fraud"
                ),
            )
            user_id, inv_id = user.id, inv.id
            await seed.commit()

        async def do_sync() -> str:
            async with factory() as sess:
                w = await sync_wallet_intelligence(
                    sess, registry, ChainNetwork.BITCOIN, BTC_GENESIS_ADDR
                )
                await sess.commit()
                return w.id

        wallet_ids = await asyncio.gather(*[do_sync() for _ in range(4)])
        assert len(set(wallet_ids)) == 1
        wallet_id = wallet_ids[0]

        async def do_link() -> str:
            async with factory() as sess:
                u = await sess.get(type(user), user_id)
                assert u is not None
                link = await link_wallet_to_investigation(
                    sess,
                    registry,
                    u,
                    inv_id,  # type: ignore[arg-type]
                    LinkInvestigationWalletRequest(
                        network=ChainNetwork.BITCOIN, address=BTC_GENESIS_ADDR
                    ),
                )
                await sess.commit()
                return link.id

        link_ids = await asyncio.gather(*[do_link() for _ in range(4)])
        assert len(set(link_ids)) == 1

        async with factory() as check:
            count = (
                await check.execute(
                    text(
                        "SELECT count(*) FROM investigation_audit_events "
                        "WHERE investigation_id = :i AND event_type = 'WALLET_LINKED'"
                    ),
                    {"i": inv_id},
                )
            ).scalar_one()
            assert count == 1
            rep = await verify_investigation_audit_chain(check, inv_id)
            assert rep.valid is True
    finally:
        async with factory() as clean:
            if inv_id:
                await clean.execute(
                    text("DELETE FROM investigation_wallets WHERE investigation_id = :i"),
                    {"i": inv_id},
                )
                await clean.execute(
                    text("DELETE FROM investigation_audit_events WHERE investigation_id = :i"),
                    {"i": inv_id},
                )
                await clean.execute(text("DELETE FROM investigations WHERE id = :i"), {"i": inv_id})
            if wallet_id:
                await clean.execute(
                    text("DELETE FROM investigation_wallets WHERE wallet_profile_id = :w"),
                    {"w": wallet_id},
                )
                await clean.execute(
                    text("DELETE FROM wallet_profiles WHERE id = :w"), {"w": wallet_id}
                )
            if user_id:
                await clean.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
            await clean.commit()
        await engine.dispose()
