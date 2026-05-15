from typing import Any, Optional, TypeVar

from app.config import get_settings

T = TypeVar("T")


def resolve_content(
    translations: list[dict[str, Any]],
    requested: str,
) -> Optional[dict[str, Any]]:
    """
    Fallback chain: requested locale → yo (default) → null.
    Never silently fall back to English or other non-default locales.
    """
    settings = get_settings()
    by_locale = {t["locale"]: t for t in translations}

    direct = by_locale.get(requested)
    if direct:
        return {
            **direct,
            "is_fallback": False,
        }

    base = by_locale.get(settings.default_locale)
    if base:
        return {
            **base,
            "is_fallback": requested != settings.default_locale,
        }

    return None
