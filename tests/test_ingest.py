import json

from portal import ingest


def make_fake():
    calls = []

    def fake(endpoint, params):
        calls.append((endpoint, params))
        if endpoint == "calendar":
            return json.dumps([{"week": 1, "seasonType": "regular"},
                               {"week": 1, "seasonType": "postseason"}]).encode()
        return json.dumps([{"endpoint": endpoint, **params}]).encode()
    return fake, calls


def test_cache_hit_makes_zero_calls(tmp_path):
    fake, calls = make_fake()
    first = ingest.fetch("talent", 2024, raw_dir=tmp_path, call=fake)
    assert len(calls) == 1 and calls[0] == ("talent", {"year": 2024})
    assert (tmp_path / "talent" / "2024.json").exists()
    second = ingest.fetch("talent", 2024, raw_dir=tmp_path, call=fake)
    assert second == first
    assert len(calls) == 1  # cache hit: no API call
    log = json.loads((tmp_path / "_call_log.json").read_text())
    assert len(log) == 1 and log[0]["endpoint"] == "talent"


def test_weekly_keys_and_cache(tmp_path):
    fake, calls = make_fake()
    ingest.pull_weekly(2024, raw_dir=tmp_path, call=fake)
    assert len(calls) == 3  # calendar + 2 weeks
    assert (tmp_path / "game_player_stats" / "2024_postseason_w01.json").exists()
    ingest.pull_weekly(2024, raw_dir=tmp_path, call=fake)
    assert len(calls) == 3


def test_quota_guard(tmp_path, monkeypatch):
    fake, calls = make_fake()
    monkeypatch.setattr(ingest, "QUOTA_GUARD", 1)
    ingest.fetch("talent", 2023, raw_dir=tmp_path, call=fake)
    try:
        ingest.fetch("talent", 2022, raw_dir=tmp_path, call=fake)
        raise AssertionError("guard did not trip")
    except RuntimeError:
        pass
    assert len(calls) == 1


def test_refresh_drops_only_that_season(tmp_path):
    fake, _ = make_fake()
    ingest.fetch("talent", 2026, raw_dir=tmp_path, call=fake)
    ingest.fetch("talent", 2025, raw_dir=tmp_path, call=fake)
    ingest.refresh(2026, raw_dir=tmp_path)
    assert not (tmp_path / "talent" / "2026.json").exists()
    assert (tmp_path / "talent" / "2025.json").exists()
