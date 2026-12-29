"""Secure CLI bootstrap for creating the first BLOCKTRACE AI ADMIN account.

Rules:
- Runs strictly when zero ADMIN accounts exist in the database.
- Never uses hardcoded default credentials.
- Reads from BOOTSTRAP_ADMIN_EMAIL / BOOTSTRAP_ADMIN_NAME / BOOTSTRAP_ADMIN_PASSWORD
  or prompts interactively using getpass (password never echoed or logged).

Usage:
    uv run python scripts/bootstrap_admin.py
"""

import asyncio
import getpass
import os
import sys

from apps.api.app.core.config import get_settings
from apps.api.app.db.session import db_manager
from apps.api.app.modules.auth.service import AccountProvisioningError, bootstrap_admin


def _read_inputs() -> tuple[str, str, str]:
    email = os.environ.get("BOOTSTRAP_ADMIN_EMAIL") or input("Admin email: ").strip()
    display_name = os.environ.get("BOOTSTRAP_ADMIN_NAME") or input("Admin display name: ").strip()
    password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD") or getpass.getpass(
        "Admin password (min 12 chars): "
    )
    return email, display_name, password


async def _run() -> int:
    settings = get_settings()
    if not settings.database_configured:
        print("ERROR: DATABASE_URL is not configured.", file=sys.stderr)
        return 1

    email, display_name, password = _read_inputs()
    db_manager.initialize(settings)
    try:
        async for session in db_manager.session():
            user = await bootstrap_admin(
                session,
                email=email,
                display_name=display_name,
                password=password,
            )
            print(f"Bootstrap succeeded. Created ADMIN account id={user.id} email={user.email}")
        return 0
    except AccountProvisioningError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        await db_manager.dispose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_run()))
