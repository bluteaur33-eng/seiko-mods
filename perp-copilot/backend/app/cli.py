"""Admin CLI (run on the server only, e.g. `docker compose exec api python -m app.cli create-admin`).

Commands:
  create-admin           create THE single admin (refuses if one exists)
  reset-password         change the admin password and revoke every session
  enable-totp            (re)generate a TOTP secret and print the otpauth URI
  disable-totp
  revoke-all-sessions    log out every device
"""
from __future__ import annotations

import asyncio
import getpass
import sys

import pyotp
from sqlalchemy import select, update

from app import db as dbm
from app.config import get_settings
from app.models import AdminUser, AuditLog, AuthSession
from app.security import hash_password, new_totp_secret


def _ask_password() -> str:
    p1 = getpass.getpass("Password (min 12 chars): ")
    p2 = getpass.getpass("Repeat: ")
    if p1 != p2:
        sys.exit("passwords differ")
    return p1


async def _run(cmd: str) -> None:
    dbm.init_engine(get_settings().database_url)
    await dbm.create_all()
    async with dbm.sessionmaker()() as db:
        admin = (await db.execute(select(AdminUser))).scalar_one_or_none()
        if cmd == "create-admin":
            if admin:
                sys.exit("an admin already exists: this app is single-user")
            username = input("Username: ").strip()
            db.add(AdminUser(username=username, password_hash=hash_password(_ask_password())))
            db.add(AuditLog(event="admin_created"))
            await db.commit()
            print("admin created. Strongly recommended next: python -m app.cli enable-totp")
            return
        if admin is None:
            sys.exit("no admin: run create-admin first")
        if cmd == "reset-password":
            admin.password_hash = hash_password(_ask_password())
            await db.execute(update(AuthSession).values(revoked=True))
            db.add(AuditLog(event="password_reset"))
        elif cmd == "enable-totp":
            admin.totp_secret = new_totp_secret()
            uri = pyotp.TOTP(admin.totp_secret).provisioning_uri(name=admin.username, issuer_name="PerpCopilot")
            print("Add this to your authenticator app (then clear your terminal):\n", uri)
            db.add(AuditLog(event="totp_enabled"))
        elif cmd == "disable-totp":
            admin.totp_secret = None
            db.add(AuditLog(event="totp_disabled"))
        elif cmd == "revoke-all-sessions":
            await db.execute(update(AuthSession).values(revoked=True))
            db.add(AuditLog(event="sessions_revoked_all"))
        else:
            sys.exit(__doc__)
        await db.commit()
        print("done")


if __name__ == "__main__":
    asyncio.run(_run(sys.argv[1] if len(sys.argv) > 1 else ""))
