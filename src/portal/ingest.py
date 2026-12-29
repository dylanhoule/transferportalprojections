"""Phase 1: CFBD ingestion. Every API call in the project goes through `fetch`.

Cache layout: data/raw/<endpoint>/<key>.json where key is the season, or
<season>_<seasontype>_w<NN> for the weekly game player stats endpoint.
A cache hit never touches the API. Each real call is appended to
data/raw/_call_log.json so the monthly quota can be tracked across runs.
"""
import argparse
import datetime as dt
import json
import logging
import os
from pathlib import Path

log = logging.getLogger("portal.ingest")

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
QUOTA_GUARD = 2500  # stop before the assumed 3,000/month quota

FIRST_SEASON = 2018
RECRUIT_FIRST = 2014
CURRENT_CYCLE = 2027  # portal year= value of the in-progress cycle (see README)
LATEST_SEASON = CURRENT_CYCLE - 1

# endpoint -> (api class, method, fixed kwargs). Param names verified against cfbd 5.34.3.
ENDPOINTS = {
    "transfer_portal": ("PlayersApi", "get_transfer_portal", {}),
    "player_season_stats": ("StatsApi", "get_player_season_stats", {"season_type": "both"}),
    "ppa_player_season": ("MetricsApi", "get_predicted_points_added_by_player_season", {}),
    "player_usage": ("PlayersApi", "get_player_usage", {}),
    "advanced_season_stats": ("StatsApi", "get_advanced_season_stats", {}),
    "team_stats": ("StatsApi", "get_team_stats", {}),
    "talent": ("TeamsApi", "get_talent", {}),
    "returning_production": ("PlayersApi", "get_returning_production", {}),
    "fbs_teams": ("TeamsApi", "get_fbs_teams", {}),
    "recruits": ("RecruitingApi", "get_recruits", {}),
    "calendar": ("GamesApi", "get_calendar", {}),
    "game_player_stats": ("GamesApi", "get_game_player_stats", {}),
}
SEASON_ENDPOINTS = [e for e in ENDPOINTS if e not in ("recruits", "game_player_stats", "calendar")]

_run_calls = 0


def cache_path(endpoint: str, season: int, week: int | None = None,
               season_type: str | None = None, raw_dir: Path = RAW) -> Path:
    key = str(season) if week is None else f"{season}_{season_type}_w{week:02d}"
    return raw_dir / endpoint / f"{key}.json"


def _call_api(endpoint: str, params: dict) -> bytes:
    import cfbd
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    key = os.environ.get("CFBD_API_KEY")
    if not key:
        raise RuntimeError("CFBD_API_KEY is not set (put it in .env)")
    api_cls, method, fixed = ENDPOINTS[endpoint]
    with cfbd.ApiClient(cfbd.Configuration(access_token=key)) as client:
        fn = getattr(getattr(cfbd, api_cls)(client), f"{method}_with_http_info")
        # raw bytes: keeps the payload exactly as served, no strict-model validation
        return fn(**{**fixed, **params}, _preload_content=False).raw_data


def _month_calls(log_path: Path) -> list:
    return json.loads(log_path.read_text()) if log_path.exists() else []


def fetch(endpoint: str, season: int, week: int | None = None, season_type: str | None = None,
          raw_dir: Path = RAW, call=_call_api):
    """Return parsed JSON for (endpoint, season[, week]). Cache first; API only on a miss."""
    global _run_calls
    path = cache_path(endpoint, season, week, season_type, raw_dir)
    if path.exists():
        return json.loads(path.read_text())

    log_path = raw_dir / "_call_log.json"
    calls = _month_calls(log_path)
    month = dt.date.today().strftime("%Y-%m")
    this_month = sum(c["date"].startswith(month) for c in calls)
    if this_month >= QUOTA_GUARD:
        raise RuntimeError(f"quota guard: {this_month} calls already this month")

    params = {"year": season}
    if week is not None:
        params["week"] = week
    if season_type is not None:
        params["season_type"] = season_type
    raw = call(endpoint, params)
    data = json.loads(raw)

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(path)

    _run_calls += 1
    calls.append({"date": dt.datetime.now().isoformat(timespec="seconds"),
                  "endpoint": endpoint, "season": season, "week": week})
    log_path.write_text(json.dumps(calls, indent=0))
    log.info("API call %s %s%s | run=%d month=%d", endpoint, season,
             f" w{week} {season_type}" if week is not None else "", _run_calls, this_month + 1)
    return data


def pull_weekly(season: int, raw_dir: Path = RAW, call=_call_api):
    """Game player stats, one call per calendar week (gives games played)."""
    cal = fetch("calendar", season, raw_dir=raw_dir, call=call)
    out = []
    for wk in cal:
        st = wk["seasonType"]
        if st not in ("regular", "postseason"):
            continue
        out.append(fetch("game_player_stats", season, week=wk["week"], season_type=st,
                         raw_dir=raw_dir, call=call))
    return out


def pull_season(season: int, raw_dir: Path = RAW, call=_call_api):
    for ep in SEASON_ENDPOINTS:
        fetch(ep, season, raw_dir=raw_dir, call=call)
    pull_weekly(season, raw_dir, call)


def pull_all(raw_dir: Path = RAW, call=_call_api):
    for yr in range(RECRUIT_FIRST, LATEST_SEASON + 1):
        fetch("recruits", yr, raw_dir=raw_dir, call=call)
    for season in range(FIRST_SEASON, LATEST_SEASON + 1):
        pull_season(season, raw_dir, call)
    fetch("transfer_portal", CURRENT_CYCLE, raw_dir=raw_dir, call=call)


def refresh(season: int, raw_dir: Path = RAW):
    """Delete one season's cache files (e.g. after bowls finish) so the next pull re-fetches."""
    n = 0
    for ep in ENDPOINTS:
        for p in (raw_dir / ep).glob(f"{season}*.json"):
            p.unlink()
            n += 1
    log.info("refresh %d: removed %d cached files", season, n)


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, help="pull one season only")
    ap.add_argument("--refresh", type=int, help="drop a season's cache before pulling")
    a = ap.parse_args()
    if a.refresh:
        refresh(a.refresh)
    if a.season:
        pull_season(a.season)
        fetch("recruits", a.season)
    else:
        pull_all()
    calls = _month_calls(RAW / "_call_log.json")
    month = dt.date.today().strftime("%Y-%m")
    log.info("done: %d API calls this run, %d this month, %d all time", _run_calls,
             sum(c["date"].startswith(month) for c in calls), len(calls))


if __name__ == "__main__":
    main()
