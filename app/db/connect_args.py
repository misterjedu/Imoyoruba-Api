"""
AsyncPG connection options shared by the SQLAlchemy engine and Alembic.

``statement_cache_size=0`` disables asyncpg's prepared-statement cache. That is
required when using PgBouncer in transaction or statement mode (e.g. Supabase's
connection pooler on port 6543); otherwise you get:

  InvalidSQLStatementNameError: prepared statement "__asyncpg_stmt_*__" does not exist
"""

from app.config import get_settings
from app.db.ssl import supabase_ssl_context


def asyncpg_connect_args() -> dict:
    settings = get_settings()
    args: dict = {"statement_cache_size": 0}
    if settings.use_database_ssl:
        args["ssl"] = supabase_ssl_context()
    return args
