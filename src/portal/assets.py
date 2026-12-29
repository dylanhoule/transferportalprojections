"""Download team logos (CFBD) and player headshots (ESPN) into site/public/img/. Reruns skip what exists."""
import json
import logging
import time
import urllib.request

import pandas as pd

from portal.clean import CLEAN
from portal.ingest import CURRENT_CYCLE, ROOT

log = logging.getLogger("portal.assets")
IMG = ROOT / "site" / "public" / "img"
HEAD = "https://a.espncdn.com/combiner/i?img=/i/headshots/college-football/players/full/{}.png&w=192&h=140"
UA = {"User-Agent": "Mozilla/5.0 (portal-projections asset fetch)"}


def get(url, dest, misses):
    if dest.exists() or url in misses:
        return
    try:
        dest.write_bytes(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15).read())
    except Exception as e:  # 404 = no image for this id; remember so reruns are free
        misses.add(url)
        log.info("skip %s (%s)", url, e)
    time.sleep(0.05)


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    (IMG / "teams").mkdir(parents=True, exist_ok=True)
    (IMG / "players").mkdir(exist_ok=True)
    mf = ROOT / "data" / "raw" / "_asset_misses.json"
    misses = set(json.loads(mf.read_text())) if mf.exists() else set()
    teams = json.loads((ROOT / "data" / "raw" / "fbs_teams" / f"{CURRENT_CYCLE - 1}.json").read_text())
    for t in teams:
        get(f"https://cdn.collegefootballdata.com/logos/256/{t['id']}.png", IMG / "teams" / f"{t['school']}.png", misses)
    m = pd.read_parquet(CLEAN / "portal_matched.parquet")
    ids = m[(m.season == CURRENT_CYCLE) & m.player_id.notna()].player_id.astype(int).unique()
    for pid in ids:
        get(HEAD.format(pid), IMG / "players" / f"{pid}.png", misses)
    mf.write_text(json.dumps(sorted(misses)))
    log.info("%d logos, %d headshots", len(list((IMG / "teams").glob("*.png"))), len(list((IMG / "players").glob("*.png"))))


if __name__ == "__main__":
    main()
