"""
bpleone.com Sports Betting / DFS Desk.

EV-finding system across DraftKings, FanDuel, Pinnacle (sharp anchor), etc.
Quant scoring: 0.40·EV% + 0.25·CLV + 0.20·Sharp_confirmation + 0.15·Liquidity.

Run:    streamlit run streamlit_app.py
Deploy: Streamlit Cloud -> betting.bpleone.com
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

import odds_api
from markets_config import MARKETS, MARKET_COLS, US_BOOKS, SHARP_BOOKS
from ev_calculator import annotate_ev, find_best_lines
from quant_score import score_bets, score_kelly
from sample_data import SAMPLE_ODDS

# ----------------------------------------------------------------------
st.set_page_config(
    page_title="Sports Betting — bpleone.com",
    page_icon="🎲",
    layout="wide",
    initial_sidebar_state="expanded",
)

GOLD = "#f5c842"
BG_CARD = "#131826"
BORDER = "#232a3e"
TEXT_DIM = "#8b94a8"
GREEN = "#4ade80"
ORANGE = "#fb923c"
RED = "#f87171"

VERDICT_COLOR = {
    "STRONG BET": GREEN,
    "BET":        "#86efac",
    "PASS":       TEXT_DIM,
    "FADE":       ORANGE,
}

st.markdown(
    f"""
    <style>
    .stApp {{ background: #0a0e1a; }}
    .block-container {{ padding-top: 1.5rem; padding-bottom: 3rem; }}
    h1, h2, h3, h4 {{ color: #e8ecf4; }}
    [data-testid="stSidebar"] {{ background: #0d1220; border-right: 1px solid {BORDER}; }}

    .stat-card {{
        background: {BG_CARD}; border: 1px solid {BORDER};
        border-radius: 12px; padding: 18px; height: 100%;
    }}
    .stat-card .label {{ color: {TEXT_DIM}; font-size: 11px; text-transform: uppercase; letter-spacing: 0.08em; }}
    .stat-card .value {{ color: #e8ecf4; font-size: 28px; font-weight: 700; margin-top: 6px; }}
    .stat-card .sub {{ color: {TEXT_DIM}; font-size: 12px; margin-top: 4px; }}

    .bet-card {{
        background: {BG_CARD}; border: 1px solid {BORDER};
        border-radius: 10px; padding: 14px 18px; margin-bottom: 10px;
    }}
    .bet-card.strong {{ border-left: 4px solid {GREEN}; }}
    .bet-card.fade   {{ border-left: 4px solid {RED}; }}

    .disclaimer {{
        background: rgba(248, 113, 113, 0.05);
        border: 1px solid rgba(248, 113, 113, 0.3);
        color: #fca5a5;
        padding: 10px 16px;
        border-radius: 8px;
        font-size: 12px;
        margin-bottom: 18px;
    }}
    </style>
    """,
    unsafe_allow_html=True,
)


# ----------------------------------------------------------------------
@st.cache_data(ttl=60, show_spinner=False)
def load_odds_rows() -> list[dict]:
    """Pull odds from disk cache if present, else API, else sample data."""
    # 1. local snapshot
    snap = Path("odds_snapshot.json")
    if snap.exists():
        try:
            data = json.loads(snap.read_text(encoding="utf-8"))
            if data.get("rows"):
                return data["rows"]
        except Exception:
            pass

    # 2. live API if key is set
    if odds_api.ODDS_API_KEY:
        out: list[dict] = []
        # Phase 1: just NFL spreads + totals + ML to stay under quota
        for sport in ("americanfootball_nfl", "basketball_nba", "baseball_mlb"):
            events = odds_api.get_odds(sport, markets="h2h,spreads,totals", regions="us")
            out.extend(odds_api.normalize_odds(events))
        if out:
            return out

    # 3. fallback: synthetic
    return list(SAMPLE_ODDS)


rows = load_odds_rows()
annotated = annotate_ev(list(rows))
scores = score_bets(annotated)
score_by_id = {(s.event_id, s.book, s.market, s.name, s.point): s for s in scores}


# Snapshot of metadata
meta = {
    "rows": len(rows),
    "api_key_set": bool(odds_api.ODDS_API_KEY),
    "quota": odds_api.get_quota() if odds_api.ODDS_API_KEY else None,
    "source": (
        "live" if odds_api.ODDS_API_KEY and rows and not any(r.get("event_id", "").startswith("nfl_phi_chi") for r in rows[:3])
        else "sample"
    ),
}


def annotated_df() -> pd.DataFrame:
    """Build the full bets dataframe with verdict columns."""
    rows_out = []
    for r in annotated:
        key = (r["event_id"], r["book"], r["market"], r["name"], r.get("point"))
        s = score_by_id.get(key)
        rows_out.append({
            "Event": f"{r.get('away')} @ {r.get('home')}",
            "Sport": r.get("sport_key", "").replace("_", " "),
            "Market": r.get("market_label") or r.get("market"),
            "Side": (r.get("description") + " — " if r.get("description") else "") + str(r.get("name") or ""),
            "Line": r.get("point"),
            "Book": r.get("book_title") or r.get("book"),
            "Price": r.get("price"),
            "Implied %": (r["implied_prob"] * 100) if r.get("implied_prob") is not None else None,
            "True %": (r["true_prob"] * 100) if r.get("true_prob") is not None else None,
            "EV %": r.get("ev_pct"),
            "Composite": s.composite if s else None,
            "Verdict": s.verdict if s else None,
            "Commences": r.get("commence_time", "")[:16].replace("T", " "),
        })
    return pd.DataFrame(rows_out)


def fmt_price(p) -> str:
    if p is None or pd.isna(p):
        return "—"
    p = float(p)
    return f"+{int(p)}" if p > 0 else str(int(p))


# ----------------------------------------------------------------------
# Sidebar
# ----------------------------------------------------------------------
with st.sidebar:
    st.markdown("### 🎲 Sports Betting Desk")
    st.caption("EV-finder · sharps anchored to Pinnacle")
    st.markdown("---")

    view = st.radio(
        "View",
        ["🔥 Daily Action", "📊 All Bets", "💼 Tickets", "📈 Hot Markets", "💰 Sizer",
         "📉 Analytics", "🔮 Projections", "🎰 DFS Optimizer", "📺 Live Track", "ℹ️ Methodology"],
        index=0,
        label_visibility="collapsed",
    )

    st.markdown("---")
    st.caption(f"Data source: **{meta['source']}**")
    if meta["api_key_set"]:
        st.caption("ODDS_API_KEY: ✅ set")
        if meta.get("quota"):
            st.caption(f"Quota: {meta['quota']['remaining']} remaining")
    else:
        st.caption("ODDS_API_KEY: ❌ not set")
        st.caption("Set the env var to fetch live odds")
    st.caption(f"Rows: {len(rows)}")
    if st.button("🔄 Refresh", width="stretch"):
        st.cache_data.clear()
        st.rerun()


# ----------------------------------------------------------------------
# Disclaimer
# ----------------------------------------------------------------------
if view != "ℹ️ Methodology":
    st.markdown(
        "<div class='disclaimer'>For personal +EV research only. "
        "Sports betting is not legal in California (as of 2026). "
        "Use offshore books at your own risk. Never bet more than you can afford to lose. "
        "Past performance does not predict future results.</div>",
        unsafe_allow_html=True,
    )


# ----------------------------------------------------------------------
# Pages
# ----------------------------------------------------------------------
def page_daily_action():
    st.markdown("## 🔥 Daily Action")
    st.caption("Today's strongest +EV signals. Anchored to Pinnacle's de-vigged probabilities. "
               "Best-price-across-books surfaced for execution.")

    df = annotated_df()
    df_buys = df[df["Verdict"].isin(["STRONG BET", "BET"])].copy()
    df_buys = df_buys.sort_values("Composite", ascending=False).head(20)

    cols = st.columns(4)
    n_strong = (df["Verdict"] == "STRONG BET").sum()
    n_bet = (df["Verdict"] == "BET").sum()
    avg_ev = df[df["Verdict"].isin(["STRONG BET", "BET"])]["EV %"].mean()
    n_books = df["Book"].nunique()
    with cols[0]:
        st.markdown(f"<div class='stat-card'><div class='label'>STRONG BETs</div>"
                    f"<div class='value' style='color:{GREEN}'>{n_strong}</div></div>",
                    unsafe_allow_html=True)
    with cols[1]:
        st.markdown(f"<div class='stat-card'><div class='label'>BETs</div>"
                    f"<div class='value'>{n_bet}</div></div>", unsafe_allow_html=True)
    with cols[2]:
        ev_str = f"{avg_ev:+.2f}%" if pd.notna(avg_ev) else "—"
        st.markdown(f"<div class='stat-card'><div class='label'>Avg EV (BETs)</div>"
                    f"<div class='value' style='color:{GREEN if (avg_ev or 0) > 0 else TEXT_DIM}'>{ev_str}</div></div>",
                    unsafe_allow_html=True)
    with cols[3]:
        st.markdown(f"<div class='stat-card'><div class='label'>Books Tracked</div>"
                    f"<div class='value'>{n_books}</div></div>", unsafe_allow_html=True)

    st.markdown("---")

    if df_buys.empty:
        st.info("No active BET signals. Check 'All Bets' for the full universe.")
        return

    # Render styled table
    styled = df_buys.style.format({
        "Price": fmt_price, "Line": lambda v: f"{v:+.1f}" if pd.notna(v) and v != 0 else ("—" if pd.isna(v) else f"{v:.1f}"),
        "Implied %": "{:.1f}%", "True %": "{:.1f}%", "EV %": "{:+.2f}%", "Composite": "{:.1f}",
    })
    styled = styled.map(
        lambda v: f"background-color: {VERDICT_COLOR.get(v, '#232a3e')}; color: #0a0e1a; font-weight: 700",
        subset=["Verdict"],
    )
    st.dataframe(styled, width="stretch", hide_index=True, height=520)


def page_all_bets():
    st.markdown("## 📊 All Bets")
    df = annotated_df()
    fcols = st.columns(4)
    with fcols[0]:
        sport_pf = st.multiselect("Sport", sorted(df["Sport"].unique()),
                                  default=sorted(df["Sport"].unique()))
    with fcols[1]:
        market_pf = st.multiselect("Market", sorted(df["Market"].unique()),
                                   default=sorted(df["Market"].unique()))
    with fcols[2]:
        book_pf = st.multiselect("Book", sorted(df["Book"].unique()),
                                 default=sorted(df["Book"].unique()))
    with fcols[3]:
        verdict_pf = st.multiselect("Verdict",
                                    ["STRONG BET", "BET", "PASS", "FADE"],
                                    default=["STRONG BET", "BET", "PASS"])

    min_ev = st.slider("Min EV %", -10.0, 15.0, -5.0, 0.5)

    df = df[df["Sport"].isin(sport_pf) & df["Market"].isin(market_pf)
            & df["Book"].isin(book_pf) & df["Verdict"].isin(verdict_pf)]
    df = df[df["EV %"].fillna(-99) >= min_ev]
    df = df.sort_values("Composite", ascending=False, na_position="last")

    st.caption(f"{len(df)} bets after filters")
    styled = df.style.format({
        "Price": fmt_price, "Line": lambda v: f"{v:+.1f}" if pd.notna(v) and v != 0 else ("—" if pd.isna(v) else f"{v:.1f}"),
        "Implied %": "{:.1f}%", "True %": "{:.1f}%", "EV %": "{:+.2f}%", "Composite": "{:.1f}",
    })
    styled = styled.map(
        lambda v: f"background-color: {VERDICT_COLOR.get(v, '#232a3e')}; color: #0a0e1a; font-weight: 700",
        subset=["Verdict"],
    )
    st.dataframe(styled, width="stretch", hide_index=True, height=550)

    csv = df.to_csv(index=False).encode("utf-8")
    st.download_button("⬇ Export CSV", data=csv,
                       file_name=f"betting_universe_{datetime.now():%Y%m%d}.csv",
                       mime="text/csv")


def page_tickets():
    st.markdown("## 💼 Tickets")
    st.caption("Your active bets. Live P&L if odds move in your favor.")
    tix_file = Path("tickets.json")
    tickets = []
    if tix_file.exists():
        try:
            tickets = json.loads(tix_file.read_text(encoding="utf-8"))
        except Exception:
            pass

    with st.form("add_ticket"):
        cols = st.columns([2, 1, 1, 1, 1])
        with cols[0]:
            sport = st.selectbox("Sport", ["NFL", "NBA", "MLB", "NHL", "UFC", "EPL", "ATP", "Other"])
        with cols[1]:
            side = st.text_input("Side", placeholder="e.g. Bears +3")
        with cols[2]:
            price = st.number_input("Price", value=-110.0, step=5.0)
        with cols[3]:
            stake = st.number_input("Stake $", min_value=0.0, value=100.0, step=10.0)
        with cols[4]:
            book = st.selectbox("Book", US_BOOKS + ["other"])
        notes = st.text_input("Notes / thesis", placeholder="Why this bet?")
        submit = st.form_submit_button("Log ticket")
        if submit and side and stake > 0:
            dec = (1 + price / 100.0) if price > 0 else (1 + 100.0 / (-price))
            tickets.append({
                "id": f"BT{len(tickets)+1:04d}",
                "sport": sport, "side": side, "price": price, "stake": stake,
                "book": book, "notes": notes, "status": "OPEN",
                "potential_win": round(stake * (dec - 1), 2),
                "logged_at": datetime.utcnow().isoformat() + "Z",
            })
            tix_file.write_text(json.dumps(tickets, indent=2), encoding="utf-8")
            st.success(f"Logged ticket {tickets[-1]['id']}")
            st.rerun()

    if not tickets:
        st.info("No tickets logged yet.")
        return

    df = pd.DataFrame(tickets)
    open_tix = df[df["status"] == "OPEN"]
    closed_tix = df[df["status"] != "OPEN"]
    cols = st.columns(4)
    with cols[0]:
        st.markdown(f"<div class='stat-card'><div class='label'>Open</div>"
                    f"<div class='value'>{len(open_tix)}</div></div>", unsafe_allow_html=True)
    with cols[1]:
        st.markdown(f"<div class='stat-card'><div class='label'>Settled</div>"
                    f"<div class='value'>{len(closed_tix)}</div></div>", unsafe_allow_html=True)
    with cols[2]:
        at_risk = open_tix["stake"].sum() if "stake" in open_tix else 0
        st.markdown(f"<div class='stat-card'><div class='label'>At Risk</div>"
                    f"<div class='value'>${at_risk:,.0f}</div></div>", unsafe_allow_html=True)
    with cols[3]:
        pot = open_tix["potential_win"].sum() if "potential_win" in open_tix else 0
        st.markdown(f"<div class='stat-card'><div class='label'>Potential Win</div>"
                    f"<div class='value' style='color:{GREEN}'>${pot:,.0f}</div></div>",
                    unsafe_allow_html=True)

    st.dataframe(df.style.format({"price": fmt_price, "stake": "${:,.0f}",
                                  "potential_win": "${:,.0f}"}),
                 width="stretch", hide_index=True)


def page_hot_markets():
    st.markdown("## 📈 Hot Markets")
    st.caption("Where the sharps and the squares disagree most. Big EV gaps + big sharp signals.")
    df = annotated_df()
    df = df.dropna(subset=["EV %"])
    df = df.sort_values("EV %", ascending=False).head(15)
    if df.empty:
        st.info("No EV-annotated bets right now.")
        return
    st.markdown("##### Top 15 by EV %")
    styled = df.style.format({
        "Price": fmt_price, "EV %": "{:+.2f}%", "Composite": "{:.1f}",
        "Implied %": "{:.1f}%", "True %": "{:.1f}%",
    })
    styled = styled.map(
        lambda v: f"background-color: {VERDICT_COLOR.get(v, '#232a3e')}; color: #0a0e1a; font-weight: 700",
        subset=["Verdict"],
    )
    st.dataframe(styled, width="stretch", hide_index=True, height=500)

    # Group by event — surface events with multiple +EV bets (steam candidates)
    st.markdown("##### Events with multiple +EV opportunities")
    by_event = defaultdict(list)
    for r in annotated:
        if r.get("ev_pct") is not None and r["ev_pct"] > 0:
            by_event[r["event_id"]].append(r)
    multi = {k: v for k, v in by_event.items() if len(v) >= 2}
    if not multi:
        st.caption("No events with multiple +EV bets — try lowering the threshold.")
    for ev_id, items in multi.items():
        ev_name = f"{items[0].get('away')} @ {items[0].get('home')}"
        st.markdown(f"**{ev_name}** — {len(items)} +EV bets")
        for it in sorted(items, key=lambda x: x["ev_pct"], reverse=True)[:5]:
            st.caption(f"  {it['book']:12s} {it['market_label']:14s} {it['name'][:20]:20s} pt={it.get('point')} price={fmt_price(it['price'])} EV={it['ev_pct']:+.2f}%")


def page_sizer():
    st.markdown("## 💰 Stake Sizer")
    st.caption("Half-Kelly sizing on +EV bets, capped at 2% of bankroll per ticket. "
               "Discipline > heroics.")

    cols = st.columns(3)
    with cols[0]:
        bankroll = st.number_input("Bankroll ($)", min_value=100.0, value=5000.0, step=100.0)
    with cols[1]:
        fractional = st.slider("Kelly fraction", 0.1, 1.0, 0.5, 0.05,
                               help="0.5 = half-Kelly. Lower = more conservative.")
    with cols[2]:
        cap_pct = st.slider("Hard cap per bet (%)", 0.5, 5.0, 2.0, 0.25)

    df = annotated_df()
    df = df[df["Verdict"].isin(["STRONG BET", "BET"])].copy()
    df = df.sort_values("Composite", ascending=False)

    df["Stake $"] = df["EV %"].apply(lambda ev: score_kelly(ev, bankroll, fractional=fractional, cap_pct=cap_pct))
    df["Stake %"] = df["Stake $"] / bankroll * 100

    total_stake = df["Stake $"].sum()
    cash_left = bankroll - total_stake
    cols = st.columns(3)
    with cols[0]:
        st.markdown(f"<div class='stat-card'><div class='label'>Bankroll</div>"
                    f"<div class='value'>${bankroll:,.0f}</div></div>", unsafe_allow_html=True)
    with cols[1]:
        st.markdown(f"<div class='stat-card'><div class='label'>Total Stake</div>"
                    f"<div class='value' style='color:{GOLD}'>${total_stake:,.0f}</div>"
                    f"<div class='sub'>{total_stake/bankroll*100:.1f}% of bankroll</div></div>",
                    unsafe_allow_html=True)
    with cols[2]:
        st.markdown(f"<div class='stat-card'><div class='label'>Cash Left</div>"
                    f"<div class='value' style='color:{TEXT_DIM}'>${cash_left:,.0f}</div></div>",
                    unsafe_allow_html=True)

    styled = df.style.format({
        "Price": fmt_price, "EV %": "{:+.2f}%", "Composite": "{:.1f}",
        "Stake $": "${:,.0f}", "Stake %": "{:.2f}%",
    })
    styled = styled.map(
        lambda v: f"background-color: {VERDICT_COLOR.get(v, '#232a3e')}; color: #0a0e1a; font-weight: 700",
        subset=["Verdict"],
    )
    st.dataframe(styled, width="stretch", hide_index=True, height=480)


def page_analytics():
    st.markdown("## 📉 Analytics")
    st.caption("Closing line value, ROI by sport / market, win rate — once you've logged real tickets.")

    tix_file = Path("tickets.json")
    if not tix_file.exists():
        st.info("No settled tickets yet. Log bets in the **Tickets** tab to populate analytics.")
        return
    try:
        tickets = json.loads(tix_file.read_text(encoding="utf-8"))
    except Exception:
        st.info("Couldn't read tickets.")
        return

    closed = [t for t in tickets if t.get("status") in ("WIN", "LOSS", "PUSH")]
    if not closed:
        st.info("No settled tickets yet — set ticket status to WIN/LOSS/PUSH first.")
        return

    df = pd.DataFrame(closed)
    df["Result $"] = df.apply(
        lambda r: r["potential_win"] if r["status"] == "WIN" else
                  (-r["stake"] if r["status"] == "LOSS" else 0),
        axis=1,
    )
    wins = (df["status"] == "WIN").sum()
    losses = (df["status"] == "LOSS").sum()
    pushes = (df["status"] == "PUSH").sum()
    total_pnl = df["Result $"].sum()
    total_staked = df["stake"].sum()
    roi = total_pnl / total_staked * 100 if total_staked > 0 else 0
    cols = st.columns(4)
    with cols[0]:
        st.markdown(f"<div class='stat-card'><div class='label'>Settled</div>"
                    f"<div class='value'>{len(df)}</div></div>", unsafe_allow_html=True)
    with cols[1]:
        win_rate = wins / max(1, wins + losses) * 100
        st.markdown(f"<div class='stat-card'><div class='label'>Win Rate</div>"
                    f"<div class='value'>{win_rate:.1f}%</div>"
                    f"<div class='sub'>{wins}W · {losses}L · {pushes}P</div></div>",
                    unsafe_allow_html=True)
    with cols[2]:
        color = GREEN if total_pnl >= 0 else RED
        st.markdown(f"<div class='stat-card'><div class='label'>P&L</div>"
                    f"<div class='value' style='color:{color}'>${total_pnl:+,.0f}</div></div>",
                    unsafe_allow_html=True)
    with cols[3]:
        color = GREEN if roi >= 0 else RED
        st.markdown(f"<div class='stat-card'><div class='label'>ROI</div>"
                    f"<div class='value' style='color:{color}'>{roi:+.1f}%</div></div>",
                    unsafe_allow_html=True)

    st.markdown("##### ROI by Sport")
    by_sport = df.groupby("sport").agg(
        bets=("id", "count"),
        staked=("stake", "sum"),
        pnl=("Result $", "sum"),
    )
    by_sport["roi"] = by_sport["pnl"] / by_sport["staked"] * 100
    st.dataframe(by_sport.style.format({"staked": "${:,.0f}", "pnl": "${:+,.0f}", "roi": "{:+.1f}%"}),
                 width="stretch")


def page_projections():
    st.markdown("## 🔮 Bankroll Projections")
    st.caption("If you compound at your current ROI, where does your bankroll land?")

    cols = st.columns(3)
    with cols[0]:
        start = st.number_input("Starting bankroll ($)", min_value=100.0, value=5000.0, step=100.0)
    with cols[1]:
        bets_per_week = st.slider("Bets per week", 1, 50, 10)
    with cols[2]:
        roi_pct = st.slider("Per-bet expected ROI (%)", -5.0, 10.0, 2.0, 0.5)

    weeks = list(range(53))
    bankroll = [start]
    for _ in weeks[1:]:
        bankroll.append(bankroll[-1] * (1 + (roi_pct / 100) * bets_per_week))
    df = pd.DataFrame({"Week": weeks, "Bankroll": bankroll})
    st.line_chart(df.set_index("Week"), height=320)

    final = bankroll[-1]
    multiple = final / start if start > 0 else 0
    cols = st.columns(2)
    with cols[0]:
        st.markdown(f"<div class='stat-card'><div class='label'>52-week End</div>"
                    f"<div class='value' style='color:{GOLD}'>${final:,.0f}</div></div>",
                    unsafe_allow_html=True)
    with cols[1]:
        color = GREEN if multiple >= 1 else RED
        st.markdown(f"<div class='stat-card'><div class='label'>Bankroll Multiple</div>"
                    f"<div class='value' style='color:{color}'>{multiple:.2f}x</div></div>",
                    unsafe_allow_html=True)


def page_dfs_optimizer():
    st.markdown("## 🎰 DFS Lineup Optimizer")
    st.caption("Linear-programming solver for DraftKings / FanDuel main slates. "
               "Paste a player CSV with columns `Name,Position,Salary,Projection` to optimize.")

    st.text_area(
        "Paste DK/FD player CSV",
        height=140,
        placeholder="Name,Position,Salary,Projection\nLeBron James,PF,9800,52.1\nLuka Doncic,PG,11200,58.3\n...",
        key="dfs_input",
    )

    cols = st.columns(3)
    with cols[0]:
        salary_cap = st.number_input("Salary cap", min_value=10000, value=50000, step=1000)
    with cols[1]:
        n_lineups = st.slider("Lineups to generate", 1, 10, 3)
    with cols[2]:
        site = st.selectbox("Site", ["DraftKings NBA", "FanDuel NBA", "DraftKings NFL", "FanDuel NFL"])

    if st.button("Optimize", width="stretch"):
        raw = st.session_state.get("dfs_input", "")
        if not raw.strip():
            st.warning("Paste a player CSV first.")
            return
        try:
            import io
            df = pd.read_csv(io.StringIO(raw))
            required = {"Name", "Position", "Salary", "Projection"}
            missing = required - set(df.columns)
            if missing:
                st.error(f"Missing columns: {missing}")
                return
        except Exception as e:
            st.error(f"Couldn't parse CSV: {e}")
            return

        try:
            import pulp
        except ImportError:
            st.error("`pulp` not installed. Add to requirements.txt and reinstall.")
            return

        roster = _site_roster(site)
        lineups = []
        used_combinations: set[frozenset] = set()
        for li in range(n_lineups):
            prob = pulp.LpProblem(f"dfs_{li}", pulp.LpMaximize)
            x = {i: pulp.LpVariable(f"x_{i}", cat="Binary") for i in df.index}
            # Maximize projection
            prob += pulp.lpSum(df.loc[i, "Projection"] * x[i] for i in df.index)
            # Salary cap
            prob += pulp.lpSum(df.loc[i, "Salary"] * x[i] for i in df.index) <= salary_cap
            # Position constraints
            for pos, count in roster.items():
                prob += pulp.lpSum(
                    x[i] for i in df.index
                    if pos in str(df.loc[i, "Position"]).split("/")
                ) >= count
            # Total roster size
            prob += pulp.lpSum(x[i] for i in df.index) == sum(roster.values())
            # No-repeat constraint vs prior lineups
            for prior in used_combinations:
                prob += pulp.lpSum(x[i] for i in prior) <= sum(roster.values()) - 1
            try:
                prob.solve(pulp.PULP_CBC_CMD(msg=0))
            except Exception as e:
                st.error(f"Solver failed: {e}")
                return
            picked = [i for i in df.index if x[i].value() == 1]
            if not picked:
                break
            used_combinations.add(frozenset(picked))
            lineups.append({
                "lineup": li + 1,
                "players": df.loc[picked].copy(),
                "salary": df.loc[picked, "Salary"].sum(),
                "projection": df.loc[picked, "Projection"].sum(),
            })

        for lu in lineups:
            st.markdown(f"##### Lineup {lu['lineup']} — proj {lu['projection']:.1f}, salary ${lu['salary']:,.0f}")
            st.dataframe(lu["players"], width="stretch", hide_index=True)


def _site_roster(site: str) -> dict:
    if "NBA" in site:
        return {"PG": 1, "SG": 1, "SF": 1, "PF": 1, "C": 1, "G": 1, "F": 1, "UTIL": 1}
    if "NFL" in site:
        return {"QB": 1, "RB": 2, "WR": 3, "TE": 1, "FLEX": 1, "DST": 1}
    return {"UTIL": 8}


def page_live_track():
    st.markdown("## 📺 Live Track")
    st.caption("In-progress bets with live game state. Requires polling — set up with the auto-refresh cron.")
    st.info("Hook up ESPN scoreboard polling (already proven in the Sports Hub desk) to surface live "
            "ticket P&L as games unfold. Roadmap for v2.")


def page_methodology():
    st.markdown("## ℹ️ Methodology")
    st.markdown("""
The Sports Betting / DFS desk applies the Pokemon TCG / Sports Cards scoring philosophy to bets.

#### Composite score (0-100)
```
COMPOSITE = 0.40 * EV%
          + 0.25 * CLV potential
          + 0.20 * Sharp confirmation
          + 0.15 * Liquidity / Market depth
```

#### Sub-scores

**EV %** is the headline number. We anchor "true probability" to **Pinnacle**, the world's sharpest book,
after removing the vig from their two-way market. Then for every other quote on every other book:

```
EV_% = (Pinnacle_devig_prob × decimal_payout − 1) × 100
```

A +5% EV bet has 90 in this column. A −5% EV has 10.

**CLV potential** rewards being on a price better than the market consensus. The closing line
typically moves toward the true probability, so beating consensus = systematic edge over time.

**Sharp confirmation** measures the gap between Pinnacle's de-vigged probability and the implied
probability of the price you're getting. Big gap = strong signal.

**Liquidity** is a market-depth proxy. ML / spreads / totals on major sports = 85+. Niche player
props at smaller books = 50-60. Discounts the score when execution is harder.

#### Verdict ladder
- ≥75 → **STRONG BET**
- 60-74 → **BET**
- 40-59 → **PASS**
- <40 → **FADE** (consider the other side if two-way)

#### Bankroll rules
- Half-Kelly stake recommendation (`1/2 Kelly`) on every +EV bet
- Hard cap: **2% of bankroll** per ticket regardless of EV
- Daily stop-loss: 10% of bankroll → log off
- Sample size matters: even +EV bets lose 40-50% of the time; need 1000+ to know the model works

#### Data sources
- **The Odds API** (`api.the-odds-api.com/v4`) — primary feed. Free tier 500 req/mo.
  Set `$env:ODDS_API_KEY = "..."` to enable. Without a key, the dashboard runs on
  `sample_data.SAMPLE_ODDS` (synthetic).
- **Pinnacle** (via Odds API or direct) — true-probability anchor.
- **DraftKings / FanDuel / etc.** — execution venues.

#### Bookmakers tracked
- **Sharp:** Pinnacle, BetOnline, BookMaker.eu, Circa
- **Public US:** DraftKings, FanDuel, BetMGM, Caesars, PointsBet

#### Disclaimer
Sports betting is **not legal in California** (as of 2026). Use offshore books at your own risk.
DFS is legal. Track everything for taxes — gambling income is ordinary income; losses only offset
winnings and only if you itemize.

This is not financial or gambling advice. For personal research only.
""")


# Router
if view.startswith("🔥"):
    page_daily_action()
elif view.startswith("📊"):
    page_all_bets()
elif view.startswith("💼"):
    page_tickets()
elif view.startswith("📈"):
    page_hot_markets()
elif view.startswith("💰"):
    page_sizer()
elif view.startswith("📉"):
    page_analytics()
elif view.startswith("🔮"):
    page_projections()
elif view.startswith("🎰"):
    page_dfs_optimizer()
elif view.startswith("📺"):
    page_live_track()
elif view.startswith("ℹ️"):
    page_methodology()


# Footer
st.markdown("---")
st.caption(
    f"Data: The Odds API · {len(rows)} rows · "
    f"betting.bpleone.com · {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"
)
