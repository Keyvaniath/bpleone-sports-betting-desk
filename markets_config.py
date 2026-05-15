"""
Markets tracked by the Sports Betting / DFS desk.

Each market = (key, sport_group, the-odds-api sport key, our market type,
the-odds-api markets param, label).

The Odds API sport keys (verified at api.the-odds-api.com/v4/sports):
  americanfootball_nfl
  americanfootball_ncaaf
  basketball_nba
  basketball_ncaab
  basketball_wnba
  baseball_mlb
  baseball_ncaa
  soccer_epl
  soccer_uefa_champs_league
  tennis_atp_singles
  mma_mixed_martial_arts
  icehockey_nhl

Market keys (Odds API):
  h2h         — moneyline
  spreads     — point spreads
  totals      — over/under
  player_*    — player prop markets (props subscription tier)
"""

MARKETS = [
    # NFL
    ("NFL_SPREAD",    "Football",  "americanfootball_nfl",   "spread",  "spreads",          "NFL game spreads"),
    ("NFL_TOTAL",     "Football",  "americanfootball_nfl",   "total",   "totals",           "NFL game totals (O/U)"),
    ("NFL_ML",        "Football",  "americanfootball_nfl",   "ml",      "h2h",              "NFL moneylines"),
    ("NFL_PASS_YDS",  "Football",  "americanfootball_nfl",   "prop",    "player_pass_yds",  "NFL passing yards props"),
    ("NFL_RUSH_YDS",  "Football",  "americanfootball_nfl",   "prop",    "player_rush_yds",  "NFL rushing yards props"),
    ("NFL_REC_YDS",   "Football",  "americanfootball_nfl",   "prop",    "player_reception_yds","NFL receiving yards props"),
    ("NFL_TDs",       "Football",  "americanfootball_nfl",   "prop",    "player_anytime_td","NFL TDs scored props"),

    # NCAAF
    ("CFB_SPREAD",    "Football",  "americanfootball_ncaaf", "spread",  "spreads",          "CFB spreads"),
    ("CFB_TOTAL",     "Football",  "americanfootball_ncaaf", "total",   "totals",           "CFB totals"),
    ("CFB_ML",        "Football",  "americanfootball_ncaaf", "ml",      "h2h",              "CFB moneylines"),

    # NBA
    ("NBA_SPREAD",    "Basketball","basketball_nba",         "spread",  "spreads",          "NBA spreads"),
    ("NBA_TOTAL",     "Basketball","basketball_nba",         "total",   "totals",           "NBA totals"),
    ("NBA_ML",        "Basketball","basketball_nba",         "ml",      "h2h",              "NBA moneylines"),
    ("NBA_PTS",       "Basketball","basketball_nba",         "prop",    "player_points",    "NBA player points"),
    ("NBA_REB",       "Basketball","basketball_nba",         "prop",    "player_rebounds",  "NBA player rebounds"),
    ("NBA_AST",       "Basketball","basketball_nba",         "prop",    "player_assists",   "NBA player assists"),
    ("NBA_PRA",       "Basketball","basketball_nba",         "prop",    "player_points_rebounds_assists","NBA PRA combos"),
    ("NBA_3PT",       "Basketball","basketball_nba",         "prop",    "player_threes",    "NBA 3-pointers made"),

    # NCAAB
    ("CBB_SPREAD",    "Basketball","basketball_ncaab",       "spread",  "spreads",          "NCAAB spreads"),
    ("CBB_TOTAL",     "Basketball","basketball_ncaab",       "total",   "totals",           "NCAAB totals"),

    # MLB
    ("MLB_RUNLINE",   "Baseball",  "baseball_mlb",           "spread",  "spreads",          "MLB run lines"),
    ("MLB_TOTAL",     "Baseball",  "baseball_mlb",           "total",   "totals",           "MLB totals"),
    ("MLB_ML",        "Baseball",  "baseball_mlb",           "ml",      "h2h",              "MLB moneylines"),
    ("MLB_STRIKEOUTS","Baseball",  "baseball_mlb",           "prop",    "pitcher_strikeouts","MLB pitcher strikeouts"),
    ("MLB_HITS",      "Baseball",  "baseball_mlb",           "prop",    "batter_hits",      "MLB batter hits"),

    # Soccer
    ("EPL_ML",        "Soccer",    "soccer_epl",             "ml",      "h2h",              "EPL match winners"),
    ("EPL_OVER25",    "Soccer",    "soccer_epl",             "total",   "totals",           "EPL over/under 2.5"),
    ("UCL_ML",        "Soccer",    "soccer_uefa_champs_league","ml",    "h2h",              "Champions League winners"),

    # Tennis / UFC / NHL
    ("ATP_ML",        "Tennis",    "tennis_atp_singles",     "ml",      "h2h",              "Tennis ATP moneylines"),
    ("UFC_ML",        "MMA",       "mma_mixed_martial_arts", "ml",      "h2h",              "UFC fight moneylines"),
    ("NHL_ML",        "Hockey",    "icehockey_nhl",          "ml",      "h2h",              "NHL moneylines"),
    ("NHL_TOTAL",     "Hockey",    "icehockey_nhl",          "total",   "totals",           "NHL totals"),
]

MARKET_COLS = {
    "key": 0, "sport_group": 1, "sport_key": 2, "market_type": 3,
    "odds_market": 4, "label": 5,
}


# Bookmakers tracked (the-odds-api regions)
US_BOOKS = ["draftkings", "fanduel", "betmgm", "caesars", "pointsbet"]
SHARP_BOOKS = ["pinnacle", "betonlineag", "bookmakerxch"]


def market_for(key: str) -> dict:
    for m in MARKETS:
        if m[0] == key:
            return {col: m[idx] for col, idx in MARKET_COLS.items()}
    return {}
