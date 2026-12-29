# One command: `make all`. Each stage reruns only when its inputs are newer than its outputs.
PY := uv run python -m
S  := src/portal
C  := data/clean
D  := site/public/data

.PHONY: all test site-dev refresh-current clean-derived

all: site/dist/index.html

# Ingest: re-runs are free for cached files (cache hits make no API calls).
.stamps/ingest: $(S)/ingest.py
	@mkdir -p .stamps
	$(PY) portal.ingest
	@touch $@

$(C)/player_season.parquet: .stamps/ingest $(S)/clean.py
	$(PY) portal.clean

$(C)/portal_matched.parquet: $(C)/player_season.parquet $(S)/match.py $(wildcard overrides/*.csv)
	$(PY) portal.match

$(C)/training.parquet: $(C)/portal_matched.parquet $(S)/features.py
	$(PY) portal.features

data/models/prod.pkl: $(C)/training.parquet $(S)/models.py
	$(PY) portal.models

reports/evaluation.md: data/models/prod.pkl $(S)/evaluate.py
	$(PY) portal.evaluate

site/public/img/.stamp: $(C)/portal_matched.parquet $(S)/assets.py
	$(PY) portal.assets
	@touch $@

$(D)/players.json: reports/evaluation.md site/public/img/.stamp $(S)/predict.py
	$(PY) portal.predict

site/node_modules: site/package.json
	cd site && npm install && touch node_modules

site/dist/index.html: $(D)/players.json site/node_modules $(shell find site/src -type f 2>/dev/null) site/index.html
	cd site && npm run build

test:
	uv run pytest -q

site-dev: $(D)/players.json site/node_modules
	cd site && npm run dev

# New portal entries / bowl results: drop the current cycle's portal and last season's cache, then rebuild.
refresh-current:
	$(PY) portal.ingest --refresh $$(uv run python -c "from portal.ingest import CURRENT_CYCLE as c; print(c)")
	$(PY) portal.ingest --refresh $$(uv run python -c "from portal.ingest import LATEST_SEASON as c; print(c)")
	rm -f .stamps/ingest
	$(MAKE) all

clean-derived:
	rm -rf $(C) data/models .stamps $(D) site/dist
