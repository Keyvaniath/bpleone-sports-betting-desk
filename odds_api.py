"""
The Odds API wrapper for the Sports Betting desk.

Free tier: 500 requests/month at https://the-odds-api.com (sign up, get key).
Set $env:ODDS_API_KEY = "<key>" to enable live mode.

Without a key, callers fall back to `sample_data.SAMPLE_ODDS` (synthetic seed)
so the dashboard remains usable for demo / dev.

Key endpoints used:
  GET /v4/sports                                  — list of available sports
  GET /v4/sports/{sport}/odds                     — current odds across regions
  GET /v4/sports/{sport}/events                   — upcoming events
  GET /v4/sports/{sport}/events/{id}/odds         — event-specific odds (props markets)

Pricing format: `oddsFormat=american` → ±175 etc.
                `oddsFormat=decimal`  → 1.75 etc.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import requests

ODDS_API_KEY = os.environ.get("ODDS_API_KEY", "").strip()
BASE = "https://api.the-odds-api.com/v4"
TIMEOUT = 20

_cache: dict[str, tuple[float, Any]] = {}


def _get(path: str, params: dict | None = None, ttl: int = 600) -> Any:
    if not ODDS_API_KEY:
        return None
    params = dict(params or {})
    params["apiKey"] = ODDS_API_KEY
    cache_key = path + "?" + "&".join(f"{k}={v}" for k, v in sorted(params.items()) if k != "apiKey")
    now = time.time()
    if cache_key in _cache:
        ts, val = _cache[cache_key]
        if now - ts < ttl:
            return val
    try:
        r = requests.get(BASE + path, params=params, timeout=TIMEOUT)
        if r.status_code == 401:
            print(f"[odds_api] 401 — bad key", file=sys.stderr)
            return None
        if r.status_code == 422:
            print(f"[odds_api] 422 — unsupported market: {path}", file=sys.stderr)
            return None
        r.raise_for_status()
        data = r.json()
        _cache[cache_key] = (now, data)
        # Track quota usage if present in headers
        remaining = r.headers.get("X-Requests-Remaining")
        if remaining is not None:
            _cache["__quota__"] = (now, {"remaining": int(remaining),
                                         "used": int(r.headers.get("X-Requests-Used", 0))})
        return data
    except Exception as e:
        print(f"[odds_api] {path} -> {e}", file=sys.stderr)
        return None


def get_quota() -> dict | None:
    item = _cache.get("__quota__")
    return item[1] if item else None


def list_sports(all_sports: bool = False) -> list[dict]:
    """Returns sports list. Filters to in-season if all_sports=False."""
    data = _get("/sports", params={"all": str(all_sports).lower()}, ttl=86400)
    return data or []


def get_odds(sport_key: str, markets: str = "h2h,spreads,totals",
             regions: str = "us", odds_format: str = "american") -> list[dict]:
    """Pull current odds for a sport across regions/markets.

    Returns list of events, each event has bookmakers[], each bookmaker has markets[]/outcomes[].
    """
    return _get(
        f"/sports/{sport_key}/odds",
        params={"regions": regions, "markets": markets, "oddsFormat": odds_format},
        ttl=300,
    ) or []


def get_event_odds(sport_key: str, event_id: str, markets: str,
                   regions: str = "us", odds_format: str = "american") -> dict | None:
    """Player-prop / specific-market odds for one event. Required for player props which
    The Odds API gates behind the event-specific endpoint."""
    return _get(
        f"/sports/{sport_key}/events/{event_id}/odds",
        params={"regions": regions, "markets": markets, "oddsFormat": odds_format},
        ttl=300,
    )


def get_events(sport_key: str) -> list[dict]:
    """Upcoming events for a sport."""
    return _get(f"/sports/{sport_key}/events", ttl=900) or []


# ----------------------------------------------------------------------
# Normalization
# ----------------------------------------------------------------------
def normalize_odds(events: list[dict], market_label: str = "") -> list[dict]:
    """Flatten The Odds API event/bookmaker/markets tree into a flat list of
    individual betting opportunities."""
    out = []
    for event in events:
        ev_id = event.get("id")
        home = event.get("home_team")
        away = event.get("away_team")
        commence = event.get("commence_time")
        sport_key = event.get("sport_key")
        for bm in event.get("bookmakers", []):
            bk_key = bm.get("key")
            bk_title = bm.get("title")
            last_update = bm.get("last_update")
            for mk in bm.get("markets", []):
                mk_key = mk.get("key")
                for outcome in mk.get("outcomes", []):
                    out.append({
                        "event_id": ev_id,
                        "sport_key": sport_key,
                        "commence_time": commence,
                        "home": home,
                        "away": away,
                        "book": bk_key,
                        "book_title": bk_title,
                        "last_update": last_update,
                        "market": mk_key,
                        "market_label": market_label or mk_key,
                        "name": outcome.get("name"),
                        "price": outcome.get("price"),       # american odds (-110 etc.)
                        "point": outcome.get("point"),        # spread/total line if any
                        "description": outcome.get("description"),
                    })
    return out


# ----------------------------------------------------------------------
# Probability helpers (american odds)
# ----------------------------------------------------------------------
def implied_prob(american_odds: float) -> float | None:
    """Convert American odds to implied probability. Returns None if invalid."""
    try:
        a = float(american_odds)
    except (TypeError, ValueError):
        return None
    if a == 0:
        return None
    if a > 0:
        return 100.0 / (a + 100.0)
    else:
        return -a / (-a + 100.0)


def american_to_decimal(american_odds: float) -> float | None:
    try:
        a = float(american_odds)
    except (TypeError, ValueError):
        return None
    if a > 0:
        return 1 + a / 100.0
    elif a < 0:
        return 1 + 100.0 / (-a)
    return None


def remove_vig(prob_a: float, prob_b: float) -> tuple[float, float]:
    """De-vig two-way market. Returns adjusted (p_a, p_b) that sum to 1."""
    s = prob_a + prob_b
    if s <= 0:
        return prob_a, prob_b
    return prob_a / s, prob_b / s
