# bpleone Sports Betting / DFS Desk

EV-finding system for sports betting and Daily Fantasy. Anchors true probabilities to **Pinnacle** (the sharpest book) and surfaces every +EV opportunity across DraftKings, FanDuel, BetMGM, Caesars, and offshore books.

Live at **betting.bpleone.com** *(once deployed — Streamlit Cloud → Cloudflare CNAME)*.

## What it does

```
COMPOSITE = 0.40 * EV%
          + 0.25 * CLV potential
          + 0.20 * Sharp confirmation
          + 0.15 * Liquidity / Market depth
```

For every game on every market, every book, every side — we compute Pinnacle's de-vigged true probability, compare it to the price you can actually get elsewhere, and rank by expected value.

## Markets tracked (32)

| Sport | Markets |
|---|---|
| **NFL** | spreads, totals, ML, passing yards, rushing yards, receiving yards, TDs scored |
| **CFB** | spreads, totals, ML |
| **NBA** | spreads, totals, ML, player points, rebounds, assists, PRA combos, 3-pointers |
| **NCAAB** | spreads, totals |
| **MLB** | run lines, totals, ML, pitcher strikeouts, batter hits |
| **EPL** | ML, over/under 2.5 |
| **UCL** | ML |
| **ATP / UFC / NHL** | ML and totals where available |

## Books tracked

- **Sharp anchors:** Pinnacle, BetOnline, BookMaker.eu, Circa
- **US public:** DraftKings, FanDuel, BetMGM, Caesars, PointsBet

## Views

| Tab | What |
|---|---|
| 🔥 **Daily Action** | Today's top STRONG BET / BET signals |
| 📊 **All Bets** | Full universe with sport/market/book/verdict filters + CSV export |
| 💼 **Tickets** | Your active bets w/ live P&L vs sportsbook payouts |
| 📈 **Hot Markets** | Biggest EV gaps, events with multiple +EV bets (steam candidates) |
| 💰 **Sizer** | Half-Kelly stake recommendations capped at 2% bankroll |
| 📉 **Analytics** | Win rate, ROI by sport, P&L from settled tickets |
| 🔮 **Projections** | 52-week bankroll compounding model |
| 🎰 **DFS Optimizer** | PuLP linear-programming solver for DK/FD main slates |
| 📺 **Live Track** | In-progress bets (v2 — needs game-state polling) |
| ℹ️ **Methodology** | Full scoring + bankroll-rule explanation |

## Data source

Primary: **[The Odds API](https://the-odds-api.com)** — free tier 500 req/mo. Sign up, get a key, set it:

```
# PowerShell
$env:ODDS_API_KEY = "your-key-here"
# bash
export ODDS_API_KEY=your-key-here
```

Without a key, the dashboard runs on `sample_data.SAMPLE_ODDS` — a synthetic seed of NFL/NBA/MLB/UFC bets so you can demo the system. **The +EV signals you see in sample mode are real arbitrage opportunities that exist between sharp and public books**.

## Bankroll rules baked in

- Half-Kelly sizing on every +EV bet
- Hard cap: 2% of bankroll per ticket
- Daily stop-loss: 10% of bankroll → log off
- Sample size matters: even +EV bets lose 40-50% of the time. Need 1000+ to know your model works.

## Local dev

```
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## Deploy

```
python DEPLOY.py
```

Pushes to `Keyvaniath/bpleone-sports-betting-desk`. Connect to Streamlit Cloud, point CNAME `betting.bpleone.com` → the Streamlit app.

## Files

- `streamlit_app.py` — 10-tab dashboard
- `markets_config.py` — 32-market watchlist (single source of truth)
- `odds_api.py` — The Odds API wrapper with quota tracking + cached fallback
- `ev_calculator.py` — Pinnacle de-vig + per-bet EV computation
- `quant_score.py` — Composite scoring + Kelly stake helper
- `sample_data.py` — synthetic NFL/NBA/MLB/UFC seed for no-key mode
- `requirements.txt` — streamlit, pandas, requests, altair, **pulp** (for DFS solver)

## Roadmap

- [ ] GitHub Action: daily 7am PT refresh (NFL + NBA + MLB ML/spreads/totals — under quota)
- [ ] Discord webhook on STRONG BET signal flips (mirror `sports_cards/discord_alert.py`)
- [ ] Email trade-of-the-day digest (mirror `sports_cards/trade_of_day_email.py`)
- [ ] Live in-game tracking via ESPN polling (use `data_sources.py` from `sports_hub/`)
- [ ] Player projections for DFS (FantasyPros consensus scrape)
- [ ] Ownership / chalk modeling for GPPs
- [ ] Tax helper (gambling income — Pokemon `tax_report.py` template)

## Disclaimer

Sports betting is **not legal in California** (Prop 26/27 both failed in 2022, AB-2308 pending). Use offshore books at your own risk. **DFS is legal**. Track everything for taxes — gambling income is ordinary income; losses only offset winnings and only if you itemize.

This is for personal +EV research, not gambling advice.
