# LoL Match-V5 Offline ELT & Telemetry Analyzer

A zero-dependency, cross-platform **Python** data pipeline built on Riot Games Account-V1 and Match-V5 APIs. Extracts raw match & timeline JSON into a local data lake (`raw_json/`) and transforms high-volume telemetry into structured, low-token Markdown reports and interactive SVG spatial heatmaps for post-game review.

## Features & Architecture (Dual-Rail ELT)

- **`item_dict.py`**: Unified Season 2026 English item & completed-legendary dictionary across all classes.
- **`recap.py`**: Fetches Ranked Solo/Duo (`queue=420`) matches, skips Remake games (`< 5 min`), persists deduplicated raw JSON to `raw_json/`, filters `ITEM_UNDO` fountain refunds, and generates 5-minute laning progression tables alongside unified KDA combat timelines.
- **`teamfight_analyzer.py`**: Offline sliding-window clustering (`>=3` kills within 18s) for teamfight participation status, pre-objective (`<45s`) death detection, and first legendary item spike timing deltas.
- **`season_aggregator.py`**: Cross-match aggregator supporting `--role` (`TOP`, `JUNGLE`, `MIDDLE`, `BOTTOM`, `UTILITY`) and `--champion` filtering with Win/Loss metric correlation matrices.
- **`heatmap.py`**: Zero-dependency Gaussian KDE spatial death heatmap generator (`SVG`) over Summoner's Rift coordinates (`0..14870`), color-coded by game phase (`<10m`, `10-20m`, `>20m`) with interactive hover tooltips.
- **`run_all.py`**: One-click orchestrator running the entire pipeline end-to-end with friendly HTTP 403/429 error diagnostics.

## Quick Start (Zero External Dependencies)

1. Copy `config.example.py` to `config.local.py` and insert your Riot Developer Portal `RIOT_API_KEY`.
2. Run the full pipeline in one command:
   ```bash
   python3 run_all.py --limit 1 --role TOP
Bash
python3 run_all.py --skip-fetch --limit 1 --role TOP
4. Update an expired Riot Development API key directly from CLI:
   `python3 run_all.py --set-key RGAPI-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`
5. Filter by queue mode (`SOLO` [default, 420], `FLEX` [440], `RANKED` [420+440], or `ALL`):
   `python3 run_all.py --skip-fetch --queue FLEX --role TOP`
