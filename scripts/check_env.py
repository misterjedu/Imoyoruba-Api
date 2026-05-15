"""Verify .env is ready for Supabase Cloud. Run: python -m scripts.check_env"""

from app.config import get_settings


def main() -> None:
    s = get_settings()
    missing: list[str] = []

    if "YOUR-PASSWORD" in s.database_url or "[PROJECT-REF]" in s.database_url:
        missing.append("DATABASE_URL (replace placeholders)")
    if not s.supabase_url or "supabase.co" not in s.supabase_url:
        missing.append("SUPABASE_URL")
    if not s.supabase_anon_key or s.supabase_anon_key.startswith("your-"):
        missing.append("SUPABASE_ANON_KEY (Publishable sb_publishable_... or legacy anon)")
    if not s.supabase_service_role_key or s.supabase_service_role_key.startswith("your-"):
        missing.append("SUPABASE_SERVICE_ROLE_KEY (Secret sb_secret_... or legacy service_role)")
    if (not s.supabase_jwt_secret or s.supabase_jwt_secret.startswith("your-")) and not s.supabase_url:
        missing.append("SUPABASE_URL or SUPABASE_JWT_SECRET (legacy)")

    if not s.database_url.startswith("postgresql+asyncpg://"):
        print("ERROR: DATABASE_URL must start with postgresql+asyncpg:// (not postgresql://)")
        missing.append("fix DATABASE_URL driver prefix (+asyncpg)")
    if "localhost:54322" in s.migration_database_url:
        print("ERROR: Still using Docker localhost URL — paste Supabase strings from dashboard")
        missing.append("DATABASE_MIGRATION_URL → Supabase direct :5432")
    if not s.use_database_ssl:
        print("WARN: Set DATABASE_SSL=true for Supabase Cloud")

    if missing:
        print("Still need to set in .env:")
        for m in missing:
            print(f"  - {m}")
        print("\nGuide: docs/SUPABASE_CLOUD.md")
        raise SystemExit(1)

    print("OK: Supabase env looks configured.")
    print(f"  Runtime DB: {s.database_url[:50]}...")
    if s.database_migration_url:
        print(f"  Migration DB: {s.migration_database_url[:50]}...")
    print(f"  SSL: {s.use_database_ssl}")


if __name__ == "__main__":
    main()
