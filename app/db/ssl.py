import ssl

import certifi

from app.config import get_settings


def supabase_ssl_context() -> ssl.SSLContext:
    """SSL for Supabase/asyncpg. Uses certifi; optional skip-verify for dev proxies."""
    settings = get_settings()
    if not settings.database_ssl_verify:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    return ssl.create_default_context(cafile=certifi.where())
