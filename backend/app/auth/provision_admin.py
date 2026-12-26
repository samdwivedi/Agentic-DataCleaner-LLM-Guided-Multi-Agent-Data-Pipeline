"""
Secure Administrator Provisioning Utility & Env Bootstrap.

Usage (from project root with PYTHONPATH=backend):
    .venv\\Scripts\\python.exe -m app.auth.provision_admin --email admin@company.com --name "Security Admin"
"""

from __future__ import annotations

import argparse
import getpass
import logging
import os
import sys
import uuid

from app.auth.security import hash_password, is_valid_email, validate_password_strength
from app.persistence.database import Base, SessionLocal, engine, ensure_schema_columns
from app.persistence.models import AuditEvent, UserAccount

logger = logging.getLogger(__name__)


def provision_admin_from_env() -> None:
    """
    Create or upgrade an admin account ONLY when explicitly configured via
    BOOTSTRAP_ADMIN_EMAIL + BOOTSTRAP_ADMIN_PASSWORD env vars.
    Never creates hardcoded default credentials.
    """
    email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "")
    name = (
        os.getenv("BOOTSTRAP_ADMIN_NAME", "Platform Administrator").strip()
        or "Platform Administrator"
    )

    if not email or not password:
        return
    if not is_valid_email(email):
        logger.warning("BOOTSTRAP_ADMIN_EMAIL is not a valid email; skipping admin bootstrap.")
        return

    db = SessionLocal()
    try:
        existing = db.query(UserAccount).filter(UserAccount.email == email).first()
        if existing:
            return
        db.add(
            UserAccount(
                user_id=f"usr_{uuid.uuid4().hex[:12]}",
                email=email,
                name=name,
                password_hash=hash_password(password),
                role="admin",
                organization="Platform Governance",
                email_verified=True,
                account_status="active",
                is_active=True,
            )
        )
        db.add(
            AuditEvent(
                actor_id="system_bootstrap",
                actor_email="system",
                action="ADMIN_PROVISIONED_ENV",
                target=email,
                status="success",
            )
        )
        db.commit()
        logger.info("Bootstrapped administrator account from environment for %s.", email)
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Provision an AgenticData administrator account securely."
    )
    parser.add_argument("--email", required=True, help="Administrator email address")
    parser.add_argument("--name", default="Platform Administrator", help="Full display name")
    parser.add_argument("--org", default="Platform Governance", help="Organization name")
    args = parser.parse_args()

    email = args.email.strip().lower()
    if not is_valid_email(email):
        print("Error: Invalid email address.", file=sys.stderr)
        return 1

    pw = getpass.getpass("Enter strong admin password: ")
    pw_confirm = getpass.getpass("Confirm password: ")
    if pw != pw_confirm:
        print("Error: Passwords do not match.", file=sys.stderr)
        return 1
    err = validate_password_strength(pw)
    if err:
        print(f"Error: {err}", file=sys.stderr)
        return 1

    Base.metadata.create_all(bind=engine)
    ensure_schema_columns(engine)
    db = SessionLocal()
    try:
        existing = db.query(UserAccount).filter(UserAccount.email == email).first()
        if existing:
            existing.role = "admin"
            existing.email_verified = True
            existing.account_status = "active"
            existing.is_active = True
            existing.password_hash = hash_password(pw)
            action = "ADMIN_UPDATED_CLI"
        else:
            db.add(
                UserAccount(
                    user_id=f"usr_{uuid.uuid4().hex[:12]}",
                    email=email,
                    name=args.name.strip(),
                    password_hash=hash_password(pw),
                    role="admin",
                    organization=args.org.strip(),
                    email_verified=True,
                    account_status="active",
                    is_active=True,
                )
            )
            action = "ADMIN_PROVISIONED_CLI"
        db.add(
            AuditEvent(
                actor_id="cli_operator",
                actor_email="cli",
                action=action,
                target=email,
                status="success",
            )
        )
        db.commit()
        print(f"Administrator account provisioned cleanly for {email}.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
