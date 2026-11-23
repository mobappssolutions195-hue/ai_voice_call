#!/usr/bin/env python3
"""
Database Reset Utility for Multi-Tenant AI Call Centre Platform.
Drops all tables/schemas, runs Alembic migrations (001 -> 005),
creates the Platform Owner from environment variables,
and optionally seeds demo data when DEMO_MODE=true.
"""
import sys
import os
import re
import argparse
import subprocess

# Add project root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import sqlalchemy as sa
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import engine, SessionLocal
from app.models.user import User, UserRole
from app.schemas.user import UserCreate
from app.services.auth_service import AuthService


def parse_args():
    parser = argparse.ArgumentParser(description="Reset database and run alembic migrations.")
    parser.add_argument("--yes", "-y", action="store_true", help="Skip confirmation prompt and proceed immediately.")
    parser.add_argument("--force", "-f", action="store_true", help="Allow running when APP_ENV is production.")
    return parser.parse_args()


def main():
    args = parse_args()

    # 1. Production safety guard
    app_env = os.getenv("APP_ENV", "development").strip().lower()
    if app_env == "production" and not args.force:
        print("ERROR: APP_ENV is set to 'production'. reset_db refuses to run in production without --force.", file=sys.stderr)
        sys.exit(1)

    # 2. Print target and confirmation
    raw_url = os.getenv("DATABASE_URL", settings.DATABASE_URL)
    safe_url = re.sub(r"://([^:]+):([^@]+)@", r"://\1:****@", raw_url)

    print("=======================================================")
    print("           DATABASE RESET & RE-MIGRATION               ")
    print("=======================================================")
    print(f"Target Database: {safe_url}")
    print(f"Environment:     {app_env}")
    print("WARNING: This will DROP ALL TABLES, TYPES, and DATA in the database.")
    print("Schema will be re-created from scratch via Alembic migrations (001 -> 005).")
    print("-------------------------------------------------------")

    if not args.yes:
        try:
            confirm = input("Are you sure you want to proceed? Type 'yes' to confirm: ").strip().lower()
        except EOFError:
            confirm = "no"
        if confirm != "yes":
            print("Operation aborted by user.")
            sys.exit(0)

    # 3. Drop existing schema / tables
    print("\n[1/4] Dropping existing database schema...")
    with engine.connect() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(sa.text("DROP SCHEMA public CASCADE;"))
            conn.execute(sa.text("CREATE SCHEMA public;"))
            conn.execute(sa.text("CREATE EXTENSION IF NOT EXISTS vector;"))
            conn.commit()
            print(" PostgreSQL public schema recreated and vector extension enabled.")
        else:
            # SQLite or other
            meta = sa.MetaData()
            meta.reflect(bind=conn)
            meta.drop_all(bind=conn)
            conn.execute(sa.text("DROP TABLE IF EXISTS alembic_version;"))
            conn.commit()
            print(" SQLite tables and alembic_version dropped.")

    # 4. Run Alembic upgrade head
    print("\n[2/4] Running Alembic migrations (001 -> 005)...")
    res = subprocess.run(["alembic", "upgrade", "head"], capture_output=True, text=True)
    if res.returncode != 0:
        print(res.stderr, file=sys.stderr)
        print(f"ERROR: Alembic migration failed with code {res.returncode}", file=sys.stderr)
        sys.exit(res.returncode)
    print(res.stdout.strip())
    print(" Alembic migrations applied successfully to head.")

    # 5. Create Platform Owner from environment variables
    print("\n[3/4] Creating Platform Owner...")
    owner_email = os.getenv("PLATFORM_OWNER_EMAIL")
    owner_password = os.getenv("PLATFORM_OWNER_PASSWORD")

    if not owner_email or not owner_password:
        print("ERROR: PLATFORM_OWNER_EMAIL and PLATFORM_OWNER_PASSWORD environment variables are required.", file=sys.stderr)
        print("Please export PLATFORM_OWNER_EMAIL and PLATFORM_OWNER_PASSWORD and rerun.", file=sys.stderr)
        sys.exit(1)

    with SessionLocal() as db:
        existing = db.query(User).filter(User.email == owner_email.strip().lower()).first()
        if not existing:
            owner = AuthService.create_user(
                db,
                UserCreate(
                    email=owner_email.strip().lower(),
                    password=owner_password,
                    full_name="Global Platform Owner",
                    role=UserRole.PLATFORM_OWNER,
                    organisation_id=None
                )
            )
            print(f" Platform Owner created: {owner.email}")
        else:
            print(f" Platform Owner already exists: {existing.email}")

    # 6. Seed demo data if DEMO_MODE=true
    is_demo = os.getenv("DEMO_MODE", "false").lower() in ("1", "true", "yes")
    print(f"\n[4/4] Demo mode check (DEMO_MODE={is_demo})...")
    if is_demo:
        print(" Seeding demo organisations and realistic calls/tickets...")
        from seed import run_seed
        run_seed()
    else:
        print(" DEMO_MODE is not set to true. Skipping demo data seeding.")

    print("\n=======================================================")
    print("           DATABASE RESET COMPLETED SUCCESSFULLY       ")
    print("=======================================================")


if __name__ == "__main__":
    main()

