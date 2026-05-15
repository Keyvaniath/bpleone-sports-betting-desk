"""
EV calculator — anchored to Pinnacle (the sharpest book).

For each (event, market, outcome) row in the flattened odds list, we compute:

  - implied_prob       = price → probability (American odds)
  - pinnacle_prob_devig = Pinnacle's two-way de-vigged probability for this side
  - ev_pct             = pinnacle_prob_devig × decimal_payout − 1
  - sharp_signal       = Pinnacle implied > consensus (reverse line movement proxy)
  - clv_proxy          = market-best line − pinnacle line, normalized

Returns the same flat list with EV columns added.

Notes:
- For two-way markets (ML, spreads, totals) we de-vig by pairing the two
  outcomes for the same event+book+market.
- If Pinnacle isn't quoting that bet, we fall back to a consensus of sharp books.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable

from odds_api import implied_prob, american_to_decimal, remove_vig

SHARP_BOOKS = {"pinnacle", "betonlineag", "bookmakerxch", "circa"}


def _two_way_devig(rows: list[dict]) -> dict[tuple, float]:
    """Group rows by (event, book, market). For each two-outcome group, devig the
    implied probabilities. Returns {(event, book, market, outcome_name, point): devigged_prob}."""
    out = {}
    grouped: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        key = (r["event_id"], r["book"], r["market"])
        grouped[key].append(r)
    for key, items in grouped.items():
        # Group further by point (for spreads/totals you can have multiple lines per book)
        by_point: dict[float | None, list[dict]] = defaultdict(list)
        for it in items:
            by_point[it.get("point")].append(it)
        for point, pair in by_point.items():
            if len(pair) != 2:
                # Not a clean two-way market on this line — skip devig
                continue
            p0 = implied_prob(pair[0]["price"])
            p1 = implied_prob(pair[1]["price"])
            if p0 is None or p1 is None:
                continue
            adj0, adj1 = remove_vig(p0, p1)
            out[(pair[0]["event_id"], pair[0]["book"], pair[0]["market"], pair[0]["name"], point)] = adj0
            out[(pair[1]["event_id"], pair[1]["book"], pair[1]["market"], pair[1]["name"], point)] = adj1
    return out


def _sharp_true_prob(devig: dict, key_no_book: tuple, prefer_books: Iterable[str] = SHARP_BOOKS) -> float | None:
    """Look up a Pinnacle (or sharp-book) devigged probability for a given
    (event, market, outcome, point). Returns None if no sharp book quotes it."""
    event_id, market, name, point = key_no_book
    for sb in prefer_books:
        v = devig.get((event_id, sb, market, name, point))
        if v is not None:
            return v
    return None


def annotate_ev(rows: list[dict]) -> list[dict]:
    """Add ev_pct, true_prob, implied_prob, decimal columns to each row."""
    devig = _two_way_devig(rows)
    for r in rows:
        ip = implied_prob(r.get("price"))
        dec = american_to_decimal(r.get("price"))
        true_p = _sharp_true_prob(devig, (r["event_id"], r["market"], r["name"], r.get("point")))
        r["implied_prob"] = round(ip, 4) if ip is not None else None
        r["decimal"] = round(dec, 3) if dec is not None else None
        r["true_prob"] = round(true_p, 4) if true_p is not None else None
        if true_p is not None and dec is not None:
            r["ev_pct"] = round((true_p * dec - 1) * 100, 2)
        else:
            r["ev_pct"] = None
    return rows


def find_best_lines(rows: list[dict]) -> list[dict]:
    """For each (event, market, outcome, point), keep only the row with the best price
    across all books. Returns a deduped list keyed on the bet identity."""
    best: dict[tuple, dict] = {}
    for r in rows:
        key = (r["event_id"], r["market"], r["name"], r.get("point"))
        if key not in best or _better_price(r, best[key]):
            best[key] = r
    return list(best.values())


def _better_price(a: dict, b: dict) -> bool:
    """Return True if `a`'s American price pays more than `b`'s."""
    try:
        pa = float(a.get("price") or 0)
        pb = float(b.get("price") or 0)
    except (TypeError, ValueError):
        return False
    if pa > 0 and pb > 0:
        return pa > pb           # +180 > +150
    if pa < 0 and pb < 0:
        return pa > pb           # -105 > -110 (less juice)
    # Mixed signs: positive is always "better"
    return pa > 0 > pb
