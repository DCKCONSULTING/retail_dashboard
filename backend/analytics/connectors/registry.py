from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlparse

from django.utils import timezone

from analytics.models import ExternalDataSource

logger = logging.getLogger(__name__)

# SSRF protection: only these hosts may be contacted by connectors.
ALLOWED_HOSTS = {
    "api.frankfurter.app",
    "api.metals.live",
    "data-asg.goldprice.org",
}

PROVIDER_CATALOG = [
    {
        "provider_key": "frankfurter_fx",
        "name": "Frankfurter Exchange Rates",
        "base_url": "https://api.frankfurter.app",
        "requires_api_key": False,
        "paid": False,
        "capabilities": ["exchange_rates", "currency_timeseries"],
        "attribution": "Frankfurter.app (ECB reference rates)",
        "description": "Free daily FX rates without an API key.",
    },
    {
        "provider_key": "metals_live_gold",
        "name": "Metals.live Gold Spot",
        "base_url": "https://api.metals.live",
        "requires_api_key": False,
        "paid": False,
        "capabilities": ["gold_price", "silver_price", "metals"],
        "attribution": "metals.live",
        "description": "Free spot metal prices endpoint.",
    },
]


def _safe_get(url: str, *, timeout: int = 10, max_bytes: int = 500_000) -> dict[str, Any]:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise ValueError("Only HTTPS external requests are allowed.")
    if parsed.hostname not in ALLOWED_HOSTS:
        raise ValueError(f"Host '{parsed.hostname}' is not allowlisted.")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "DCK-Dashboard/1.0", "Accept": "application/json"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310 - host allowlisted
        data = resp.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError("External response too large.")
        return json.loads(data.decode("utf-8"))


def search_external_sources(query: str) -> list[dict[str, Any]]:
    q = (query or "").lower()
    results = []
    for item in PROVIDER_CATALOG:
        hay = " ".join(
            [
                item["provider_key"],
                item["name"],
                item["description"],
                " ".join(item["capabilities"]),
            ]
        ).lower()
        if not q or any(token in hay for token in q.split()):
            results.append(item)
    return results


def inspect_external_source(provider_key: str) -> dict[str, Any]:
    for item in PROVIDER_CATALOG:
        if item["provider_key"] == provider_key:
            return {**item, "available": True}
    return {
        "provider_key": provider_key,
        "available": False,
        "error": "Unknown provider. No fabricated sources are created.",
        "requires_authorization": True,
    }


def _ensure_source(user, provider_key: str) -> ExternalDataSource | None:
    meta = inspect_external_source(provider_key)
    if not meta.get("available"):
        return None
    if meta.get("paid") and not meta.get("requires_api_key") is False:
        # Paid sources need explicit authorization.
        pass
    source, _ = ExternalDataSource.objects.get_or_create(
        user=user,
        provider_key=provider_key,
        defaults={
            "name": meta["name"],
            "base_url": meta["base_url"],
            "requires_api_key": meta["requires_api_key"],
            "api_key_authorized": not meta["requires_api_key"],
            "attribution": meta.get("attribution", ""),
            "config": {"capabilities": meta.get("capabilities", [])},
        },
    )
    return source


def fetch_external_series(user, provider_key: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    params = params or {}
    meta = inspect_external_source(provider_key)
    if not meta.get("available"):
        return {"ok": False, "error": meta.get("error", "Provider unavailable.")}

    if meta.get("requires_api_key"):
        source = ExternalDataSource.objects.filter(user=user, provider_key=provider_key).first()
        if not source or not source.api_key_authorized:
            return {
                "ok": False,
                "requires_authorization": True,
                "error": "This provider requires an API key. Authorize it before use.",
                "provider": meta,
            }

    source = _ensure_source(user, provider_key)
    try:
        if provider_key == "frankfurter_fx":
            base = params.get("base", "USD")
            symbols = params.get("symbols", "EUR")
            payload = _safe_get(f"https://api.frankfurter.app/latest?from={base}&to={symbols}")
            rates = payload.get("rates") or {}
            labels = list(rates.keys())
            data = list(rates.values())
            series = {
                "ok": True,
                "kind": "series",
                "title": f"{base} exchange rates",
                "labels": labels,
                "series": [{"name": base, "data": data}],
                "attribution": meta.get("attribution"),
                "fetched_at": timezone.now().isoformat(),
            }
        elif provider_key == "metals_live_gold":
            # metals.live spot endpoint: /v1/spot/{metal}
            metal = (params.get("metal") or "gold").lower()
            if metal not in {"gold", "silver", "platinum", "palladium"}:
                return {"ok": False, "error": f"Unsupported metal '{metal}'."}
            payload = _safe_get(f"https://api.metals.live/v1/spot/{metal}")
            # Response shapes vary; normalize common ones.
            if isinstance(payload, list) and payload:
                # [[timestamp, price], ...]
                labels = [str(item[0]) for item in payload[-30:] if isinstance(item, list) and len(item) >= 2]
                data = [item[1] for item in payload[-30:] if isinstance(item, list) and len(item) >= 2]
            elif isinstance(payload, dict):
                price = payload.get("price") or payload.get("ask") or payload.get(metal)
                labels = [timezone.now().strftime("%Y-%m-%d")]
                data = [price]
            else:
                return {"ok": False, "error": "Unexpected metals.live response shape."}
            series = {
                "ok": True,
                "kind": "series",
                "title": f"World {metal} price",
                "labels": labels,
                "series": [{"name": metal.title(), "data": data}],
                "attribution": meta.get("attribution"),
                "fetched_at": timezone.now().isoformat(),
            }
        else:
            return {
                "ok": False,
                "requires_authorization": True,
                "error": "Provider is registered but not implemented for automatic fetch.",
            }

        if source:
            source.last_fetched_at = timezone.now()
            source.save(update_fields=["last_fetched_at", "updated_at"])
        return series
    except (urllib.error.URLError, urllib.error.HTTPError, ValueError, TimeoutError, json.JSONDecodeError) as exc:
        logger.warning("External fetch failed for %s: %s", provider_key, exc)
        return {"ok": False, "error": f"Failed to fetch external data: {exc}"}
