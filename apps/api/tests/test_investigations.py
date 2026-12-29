"""Automated tests for Investigation Management lifecycle, RBAC, IDOR, search, and audit.

NOTE: Uses isolated in-memory SQLite (`aiosqlite`) for fast local verification.
Does NOT replace live PostgreSQL migration/integration testing.
"""

from collections.abc import AsyncGenerator
from unittest.mock import patch

import pytest
from apps.api.app.core.config import Settings
from apps.api.app.db.base import Base
from apps.api.app.db.session import get_db_session
from apps.api.app.main import create_app
from apps.api.app.modules.auth.models import UserRole
from apps.api.app.modules.auth.service import create_user
from apps.api.app.modules.investigations.lifecycle import (
    InvestigationStatus,
    can_transition,
)
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


def _test_settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        cors_allowed_origins="http://localhost:3000",
        session_cookie_secure=False,
        session_cookie_samesite="lax",
    )


def test_lifecycle_transition_rules() -> None:
    assert can_transition(InvestigationStatus.DRAFT, InvestigationStatus.OPEN) is True
    assert can_transition(InvestigationStatus.DRAFT, InvestigationStatus.CLOSED) is False
    assert can_transition(InvestigationStatus.OPEN, InvestigationStatus.UNDER_INVESTIGATION) is True
    assert (
        can_transition(InvestigationStatus.UNDER_INVESTIGATION, InvestigationStatus.ON_HOLD) is True
    )
    assert (
        can_transition(InvestigationStatus.ON_HOLD, InvestigationStatus.UNDER_INVESTIGATION) is True
    )
    assert (
        can_transition(InvestigationStatus.UNDER_INVESTIGATION, InvestigationStatus.CLOSED) is True
    )
    assert can_transition(InvestigationStatus.CLOSED, InvestigationStatus.OPEN) is False


@pytest.mark.asyncio
async def test_investigation_end_to_end_lifecycle_rbac_idor_and_audit() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as seed:
        admin = await create_user(
            seed,
            email="admin@bt.example",
            display_name="Admin Lead",
            password="AdminStrongPassword!123",
            role=UserRole.ADMIN,
        )
        inv1 = await create_user(
            seed,
            email="inv1@bt.example",
            display_name="Investigator One",
            password="InvOneStrongPassword!123",
            role=UserRole.INVESTIGATOR,
        )
        inv2 = await create_user(
            seed,
            email="inv2@bt.example",
            display_name="Investigator Two",
            password="InvTwoStrongPassword!123",
            role=UserRole.INVESTIGATOR,
        )
        viewer = await create_user(
            seed,
            email="viewer@bt.example",
            display_name="Viewer ReadOnly",
            password="ViewerStrongPassword!123",
            role=UserRole.VIEWER,
        )
        await seed.commit()

    async def override_db() -> AsyncGenerator[AsyncSession, None]:
        async with factory() as s:
            try:
                yield s
                if s.in_transaction():
                    await s.commit()
            except Exception:
                if s.in_transaction():
                    await s.rollback()
                raise

    settings = _test_settings()
    app = create_app()
    app.dependency_overrides[get_db_session] = override_db

    def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
        res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert res.status_code == 200
        csrf = client.cookies.get("bt_csrf") or ""
        return {"X-CSRF-Token": csrf}

    with (
        patch("apps.api.app.modules.auth.router.get_settings", return_value=settings),
        patch("apps.api.app.modules.auth.dependencies.get_settings", return_value=settings),
        TestClient(app) as client,
    ):
        # 1. Unauthenticated rejected
        assert client.get("/api/v1/investigations").status_code == 401

        # 2. Investigator 1 creates a DRAFT investigation with decimal loss
        inv1_headers = _login(client, inv1.email, "InvOneStrongPassword!123")
        create_res = client.post(
            "/api/v1/investigations",
            headers=inv1_headers,
            json={
                "title": "Suspected Rug Pull Cluster",
                "description": "Victim reported loss of funds to unknown contract.",
                "category": "DeFi Fraud",
                "fraud_typology": "Rug Pull",
                "severity": "HIGH",
                "priority": "P1",
                "open_immediately": False,
                "victim_reference": "VIC-2026-001",
                "reported_loss_amount": "12500.5000",
                "reported_loss_currency": "usd",
            },
        )
        assert create_res.status_code == 201
        created = create_res.json()
        inv_id = created["id"]
        assert created["reference_id"].startswith("BT-")
        assert created["status"] == "DRAFT"
        assert created["reported_loss_amount"] == "12500.5000"
        assert created["reported_loss_currency"] == "USD"
        assert created["evidence_summary"] == {
            "evidence_count": None,
            "wallet_count": None,
            "transaction_count": None,
        }

        # 3. Missing currency with amount rejected (400)
        bad_loss = client.post(
            "/api/v1/investigations",
            headers=inv1_headers,
            json={
                "title": "Missing currency case",
                "description": "Should fail validation because currency is omitted.",
                "category": "Fraud",
                "reported_loss_amount": "100.00",
            },
        )
        assert bad_loss.status_code == 400

        # 4. Invalid transition DRAFT -> CLOSED rejected (409)
        bad_tx = client.post(
            f"/api/v1/investigations/{inv_id}/status",
            headers=inv1_headers,
            json={"status": "CLOSED"},
        )
        assert bad_tx.status_code == 409

        # 5. Valid transitions: DRAFT -> OPEN -> UNDER_INVESTIGATION
        open_res = client.post(
            f"/api/v1/investigations/{inv_id}/status",
            headers=inv1_headers,
            json={"status": "OPEN"},
        )
        assert open_res.status_code == 200
        assert open_res.json()["status"] == "OPEN"
        assert open_res.json()["opened_at"] is not None

        under_res = client.post(
            f"/api/v1/investigations/{inv_id}/status",
            headers=inv1_headers,
            json={"status": "UNDER_INVESTIGATION"},
        )
        assert under_res.status_code == 200
        v = under_res.json()["version"]

        # 6. Update with stale optimistic version rejected (409)
        stale_res = client.patch(
            f"/api/v1/investigations/{inv_id}",
            headers=inv1_headers,
            json={"version": v - 1, "title": "Stale Update"},
        )
        assert stale_res.status_code == 409

        # 7. Valid update increments version
        upd_res = client.patch(
            f"/api/v1/investigations/{inv_id}",
            headers=inv1_headers,
            json={"version": v, "title": "Updated Rug Pull Cluster"},
        )
        assert upd_res.status_code == 200
        assert upd_res.json()["version"] == v + 1

        # 8. Investigator 1 cannot assign (ADMIN-only)
        assert (
            client.post(
                f"/api/v1/investigations/{inv_id}/assign",
                headers=inv1_headers,
                json={"assigned_to_id": inv2.id},
            ).status_code
            == 403
        )

        # 9. IDOR protection: Investigator 2 cannot view or list Inv1's case
        _login(client, inv2.email, "InvTwoStrongPassword!123")
        assert client.get(f"/api/v1/investigations/{inv_id}").status_code == 403
        assert client.get("/api/v1/investigations").json()["total"] == 0

        # 10. Viewer cannot create investigations
        viewer_headers = _login(client, viewer.email, "ViewerStrongPassword!123")
        assert (
            client.post(
                "/api/v1/investigations",
                headers=viewer_headers,
                json={
                    "title": "Blocked Viewer Case",
                    "description": "Viewers must not create cases.",
                    "category": "Fraud",
                },
            ).status_code
            == 403
        )

        # 11. ADMIN sees all, assigns viewer, searches, closes, rejects closed edit, reopens
        admin_headers = _login(client, admin.email, "AdminStrongPassword!123")
        search_res = client.get(
            "/api/v1/investigations?search=Rug%20Pull&severity=HIGH&page=1&page_size=10"
        )
        assert search_res.status_code == 200
        assert search_res.json()["total"] == 1

        assign_res = client.post(
            f"/api/v1/investigations/{inv_id}/assign",
            headers=admin_headers,
            json={"assigned_to_id": viewer.id},
        )
        assert assign_res.status_code == 200
        assert assign_res.json()["assigned_to"]["id"] == viewer.id

        # Close requires reason
        close_res = client.post(
            f"/api/v1/investigations/{inv_id}/close",
            headers=admin_headers,
            json={"closure_reason": "Referred to competent authority."},
        )
        assert close_res.status_code == 200
        assert close_res.json()["status"] == "CLOSED"

        # Editing closed case rejected (409)
        closed_edit = client.patch(
            f"/api/v1/investigations/{inv_id}",
            headers=admin_headers,
            json={"title": "Should Not Apply"},
        )
        assert closed_edit.status_code == 409

        # Admin reopens closed case
        reopen_res = client.post(
            f"/api/v1/investigations/{inv_id}/reopen",
            headers=admin_headers,
        )
        assert reopen_res.status_code == 200
        assert reopen_res.json()["status"] == "UNDER_INVESTIGATION"

        # Audit trail captures every transition
        audit_res = client.get(f"/api/v1/investigations/{inv_id}/audit")
        assert audit_res.status_code == 200
        event_types = {e["event_type"] for e in audit_res.json()}
        assert event_types == {
            "CREATED",
            "STATUS_CHANGED",
            "UPDATED",
            "ASSIGNED",
            "CLOSED",
            "REOPENED",
        }

        # Non-existent ID returns 404
        assert client.get("/api/v1/investigations/does-not-exist").status_code == 404

    await engine.dispose()


@pytest.mark.asyncio
async def test_atomic_cas_conflict_rollback_and_extra_forbid() -> None:
    from apps.api.app.modules.auth.models import AccountStatus
    from apps.api.app.modules.investigations.models import InvestigationAuditEvent
    from apps.api.app.modules.investigations.schemas import (
        CreateInvestigationRequest,
        UpdateInvestigationRequest,
    )
    from apps.api.app.modules.investigations.service import (
        InvalidAssigneeError,
        InvestigationConflictError,
        assign_investigation,
        create_investigation,
        update_investigation,
    )
    from pydantic import ValidationError
    from sqlalchemy import select

    # 1. Mass-assignment protection (extra="forbid")
    with pytest.raises(ValidationError):
        CreateInvestigationRequest(
            title="Attempt Override",
            description="Trying to inject created_by_id.",
            category="Fraud",
            created_by_id="spoofed-id",  # type: ignore[call-arg]
        )
    with pytest.raises(ValidationError):
        UpdateInvestigationRequest(
            title="Attempt Status Bypass",
            status="CLOSED",  # type: ignore[call-arg]
        )

    # 2. Separate-session concurrent optimistic locking & rollback on audit failure
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as seed:
        admin = await create_user(
            seed,
            email="lead@bt.example",
            display_name="Lead Admin",
            password="AdminStrongPassword!123",
            role=UserRole.ADMIN,
        )
        locked = await create_user(
            seed,
            email="locked@bt.example",
            display_name="Locked User",
            password="LockedStrongPassword!123",
            role=UserRole.INVESTIGATOR,
        )
        locked.status = AccountStatus.LOCKED.value
        inv = await create_investigation(
            seed,
            admin,
            CreateInvestigationRequest(
                title="Concurrency Test Case",
                description="Testing atomic CAS across separate sessions.",
                category="Fraud",
                open_immediately=True,
            ),
        )
        inv_id = inv.id
        await seed.commit()

    # Locked user cannot receive assignments
    async with factory() as s_lock:
        with pytest.raises(InvalidAssigneeError):
            await assign_investigation(s_lock, inv_id, admin, locked.id)

    # Session A commits v1 -> v2; Session B attempts stale v1 -> 409 Conflict
    async with factory() as s_a:
        await update_investigation(
            s_a,
            inv_id,
            admin,
            UpdateInvestigationRequest(version=1, title="Session A Wins"),
        )
        await s_a.commit()

    async with factory() as s_b:
        with pytest.raises(InvestigationConflictError):
            await update_investigation(
                s_b,
                inv_id,
                admin,
                UpdateInvestigationRequest(version=1, title="Session B Stale"),
            )
        await s_b.rollback()

    # If audit persistence fails, the business mutation rolls back completely
    async with factory() as s_fail:
        with (
            patch(
                "apps.api.app.modules.investigations.service._record_event",
                side_effect=RuntimeError("simulated audit failure"),
            ),
            pytest.raises(RuntimeError, match="simulated audit failure"),
        ):
            await update_investigation(
                s_fail,
                inv_id,
                admin,
                UpdateInvestigationRequest(version=2, title="Should Roll Back"),
            )
        await s_fail.rollback()

    # Verify only the initial CREATED + Session A UPDATED events exist
    async with factory() as s_verify:
        events = (
            (
                await s_verify.execute(
                    select(InvestigationAuditEvent).where(
                        InvestigationAuditEvent.investigation_id == inv_id
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(events) == 2

    await engine.dispose()
