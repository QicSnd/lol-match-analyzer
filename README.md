# LoL Match-V5 Offline ELT & Telemetry Analyzer

A lightweight, offline-capable PowerShell data pipeline built on Riot Games `Account-V1` and `Match-V5` APIs. Designed to extract raw match/timeline JSON into a local data lake and transform high-volume telemetry into structured, low-token Markdown reports for post-game review.

## Architecture (Dual-Rail ELT)
- `item_dict.ps1`: Unified Season 2026 English item & completed-legendary dictionary.
- `lol_recap.ps1`: Fetches recent Ranked Solo/Duo (`queue=420`) matches, persists raw JSON to `raw_json/` (deduplicated cache), and outputs 5-minute laning deltas, item timestamps, and death coordinates.
- `1_teamfight_analyzer.ps1`: Offline sliding-window clustering (`>=3` kills within 18s) for teamfight participation, pre-objective (`<45s`) death detection, and first legendary item spike deltas.
- `2_season_aggregator.ps1`: Cross-match aggregator supporting role filtering (`-Role TOP`, `-Role JUNGLE`, etc.) and Win/Loss metric correlation matrices.

## Setup
1. Copy `config.example.ps1` to `config.local.ps1` and insert your Riot Developer Portal API key.
2. Run `.\lol_recap.ps1` to ingest new matches into `raw_json/`.
3. Run `.\1_teamfight_analyzer.ps1` or `.\2_season_aggregator.ps1 -Role TOP` for offline telemetry analysis.