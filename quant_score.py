"""
Composite betting score for the Sports Betting / DFS desk.

Mirrors the Pokemon TCG / Sports Cards scoring philosophy adapted to bets:

  COMPOSITE = 0.40 * EV%
            + 0.25 * CLV_potential
            + 0.20 * Sharp_confirmation
            + 0.15 * Liquidity / Market_depth

Each sub-score is 0-100. Higher = stronger BET signal.

Verdict ladder:
  >= 75   STRONG BET
  60-74   BET
  40-59   PASS
  < 40    FADE (consider opposite side if a two-way market)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass
class BetScore:
    event_id: str
    book: str
    market: str
    name: str
    point: float | None
    price: float
    ev_pct: float | None
    true_prob: float | None
    implied_prob: float | None
    composite: float
    verdict: str
    momentum: float        # CLV potential proxy
    sharp_conf: float
    liquidity: float


def _ev_score(ev_pct: float | None) -> float:
    """0-100 where 0% EV = 50, +5% EV = 90, -5% EV = 10."""
    if ev_pct is None:
        return 0.0
    raw = 50 + 800 * (ev_pct / 100)  # +5% → 90, -5% → 10
    return max(0.0, min(100.0, raw))


def _clv_score(rows_for_bet: list[dict], current_row: dict) -> float:
    """How far has the line moved in your favor (or against)?
    Compare current price across books — if you're at +135 but average is +120,
    you have +CLV (closing line likely moves toward avg)."""
    try:
        prices = [float(r.get("price") or 0) for r in rows_for_bet if r.get("price") is not None]
    except (TypeError, ValueError):
        return 50.0
    if not prices:
        return 50.0
    current = float(current_row.get("price") or 0)
    # American odds: higher positive = better, less-negative = better
    # Simple: rank current vs others
    better_than = sum(1 for p in prices if _is_worse(p, current))
    if not prices:
        return 50.0
    pct_rank = 100 * better_than / max(1, len(prices) - 1)
    return pct_rank


def _is_worse(p: float, target: float) -> bool:
    """Return True if `p` pays less than `target`."""
    if p > 0 and target > 0:
        return p < target
    if p < 0 and target < 0:
        return p < target  # -120 < -110 = -120 is worse for bettor
    return target > 0 > p


def _sharp_conf_score(row: dict, sharp_devig: dict | None) -> float:
    """Sharp confirmation: how much does Pinnacle's true prob exceed implied prob?
    +5pp gap = high confirmation."""
    tp = row.get("true_prob")
    ip = row.get("implied_prob")
    if tp is None or ip is None:
        return 30.0
    gap = (tp - ip) * 100  # percentage points
    return max(0.0, min(100.0, 50 + 12 * gap))


def _liquidity_score(market_type: str, sport_key: str) -> float:
    """Proxy: ML/spread/total > props; majors > niche."""
    if not market_type:
        return 50.0
    base = {
        "h2h": 90, "spreads": 88, "totals": 85,
        "player_points": 70, "player_rebounds": 65, "player_assists": 60,
        "player_threes": 55, "player_pass_yds": 70, "player_rush_yds": 65,
        "player_reception_yds": 60, "player_anytime_td": 75,
        "pitcher_strikeouts": 60, "batter_hits": 55,
        "player_points_rebounds_assists": 55,
    }.get(market_type, 50)
    sport_bonus = 0
    if sport_key in ("americanfootball_nfl", "basketball_nba", "baseball_mlb"):
        sport_bonus = 5
    elif sport_key in ("mma_mixed_martial_arts", "tennis_atp_singles"):
        sport_bonus = -10
    return max(0.0, min(100.0, base + sport_bonus))


def _verdict(composite: float) -> str:
    if composite >= 75:
        return "STRONG BET"
    if composite >= 60:
        return "BET"
    if composite >= 40:
        return "PASS"
    return "FADE"


def score_bets(rows: list[dict]) -> list[BetScore]:
    """Take EV-annotated rows and produce BetScore objects."""
    # Group all-book quotes per bet identity for CLV comparison
    from collections import defaultdict
    by_bet: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        key = (r["event_id"], r["market"], r["name"], r.get("point"))
        by_bet[key].append(r)

    out: list[BetScore] = []
    for r in rows:
        key = (r["event_id"], r["market"], r["name"], r.get("point"))
        peers = by_bet[key]
        ev_score = _ev_score(r.get("ev_pct"))
        clv = _clv_score(peers, r)
        sharp = _sharp_conf_score(r, None)
        liq = _liquidity_score(r.get("market"), r.get("sport_key"))
        composite = 0.40 * ev_score + 0.25 * clv + 0.20 * sharp + 0.15 * liq
        composite = max(0.0, min(100.0, composite))
        out.append(BetScore(
            event_id=r["event_id"],
            book=r.get("book", ""),
            market=r.get("market", ""),
            name=r.get("name", ""),
            point=r.get("point"),
            price=float(r.get("price") or 0),
            ev_pct=r.get("ev_pct"),
            true_prob=r.get("true_prob"),
            implied_prob=r.get("implied_prob"),
            composite=round(composite, 1),
            verdict=_verdict(composite),
            momentum=round(clv, 1),
            sharp_conf=round(sharp, 1),
            liquidity=round(liq, 1),
        ))
    return out


def score_kelly(ev_pct: float | None, bankroll: float, fractional: float = 0.5,
                cap_pct: float = 2.0) -> float:
    """1/2 Kelly stake recommendation. Caps at cap_pct of bankroll."""
    if ev_pct is None or ev_pct <= 0 or bankroll <= 0:
        return 0.0
    # Kelly fraction ≈ ev_pct (simplification — assumes win odds ~ 50%)
    # Full Kelly: f = (bp - q) / b where b = decimal_odds - 1, p = true prob, q = 1-p
    # Quick proxy: half-Kelly ≈ ev_pct / 2 as bankroll %
    stake_pct = fractional * (ev_pct / 100.0)
    stake_pct = min(cap_pct / 100.0, max(0.0, stake_pct))
    return bankroll * stake_pct
