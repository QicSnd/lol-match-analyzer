# LoL Match-V5 Offline ELT & Telemetry Analyzer

A zero-dependency, cross-platform **Python** data pipeline built on Riot Games Account-V1 and Match-V5 APIs. Extracts raw match & timeline JSON into a local data lake (raw_json/) and transforms high-volume telemetry into structured, low-token Markdown reports for post-game review.

## Features & Architecture (Dual-Rail ELT)
- **item_dict.py**: Unified Season 2026 English item & completed-legendary dictionary across all classes.
- **recap.py**: Fetches Ranked Solo/Duo (queue=420) matches, persists deduplicated raw JSON to raw_json/, and generates 5-minute laning progression tables, item purchase timestamps, and death coordinate logs.
- **teamfight_analyzer.py**: Offline sliding-window clustering (>=3 kills within 18s) for teamfight participation status, pre-objective (<45s) death detection, and first legendary item spike timing deltas.
- **season_aggregator.py**: Cross-match aggregator with --role filtering (TOP, JUNGLE, MIDDLE, BOTTOM, UTILITY) and Win/Loss metric correlation matrices.

## Quick Start (Zero External Dependencies)
1. Copy config.example.py to config.local.py and insert your Riot Developer Portal API key.
2. Run: python recap.py
3. Run: python teamfight_analyzer.py --limit 3
4. Run: python season_aggregator.py --role TOP