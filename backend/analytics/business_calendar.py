from __future__ import annotations

from typing import Any

from analytics.models import BusinessProfile


# Working-day conventions are not universal. Prefer profile overrides.
# Keys are ISO-2 country codes when known; values are weekend weekday numbers
# (Monday=0 … Sunday=6) used only as soft defaults that require confirmation.
WEEKEND_DEFAULTS: dict[str, list[int]] = {
    "US": [5, 6],
    "GB": [5, 6],
    "AU": [5, 6],
    "CA": [5, 6],
    "DE": [5, 6],
    "FR": [5, 6],
    "SG": [5, 6],
    "MY": [5, 6],  # Most Malaysian states; some regions differ.
    "ID": [5, 6],
    "TH": [5, 6],
    "IN": [5, 6],
    "AE": [4, 5],  # Friday–Saturday common; confirm with user.
    "SA": [4, 5],
    "EG": [4, 5],
}


def resolve_business_calendar(profile: BusinessProfile | None) -> dict[str, Any]:
    ai_ctx = (profile.ai_business_context if profile else {}) or {}
    overrides = ai_ctx.get("operating_calendar") or {}
    country = (getattr(profile, "country", "") if profile else "") or ""
    city = (getattr(profile, "city", "") if profile else "") or ""

    weekend = overrides.get("weekend_weekdays")
    confirmed = bool(overrides.get("weekend_confirmed"))
    iso = _guess_iso(country)
    soft_default = WEEKEND_DEFAULTS.get(iso) if iso else None

    return {
        "country": country,
        "city": city,
        "country_iso": iso,
        "weekend_weekdays": weekend if weekend is not None else soft_default,
        "weekend_confirmed": confirmed,
        "needs_weekend_confirmation": weekend is None or not confirmed,
        "working_days_note": (
            "Do not assume Saturday/Sunday weekends for all countries. "
            "Ask the user to confirm working days before relying on weekend explanations."
            if (weekend is None or not confirmed)
            else "Using confirmed business operating calendar."
        ),
        "religious_or_seasonal_events": overrides.get("seasonal_events") or [],
        "source": "profile_override" if weekend is not None else "soft_regional_default",
    }


def _guess_iso(country: str) -> str | None:
    if not country:
        return None
    if len(country.strip()) == 2:
        return country.strip().upper()
    mapping = {
        "malaysia": "MY",
        "singapore": "SG",
        "united states": "US",
        "usa": "US",
        "united kingdom": "GB",
        "uk": "GB",
        "indonesia": "ID",
        "thailand": "TH",
        "india": "IN",
        "australia": "AU",
        "canada": "CA",
        "germany": "DE",
        "france": "FR",
        "uae": "AE",
        "united arab emirates": "AE",
        "saudi arabia": "SA",
        "egypt": "EG",
    }
    return mapping.get(country.strip().lower())
