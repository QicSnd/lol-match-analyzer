import argparse
import importlib.util
from api_key_manager import update_local_api_key
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR  = BASE_DIR / "reports" / "latest"


def run_step(cmd: list[str], step_name: str) -> bool:
    print(f"\n{'=' * 55}\n[STEP] {step_name}: {' '.join(cmd)}\n{'=' * 55}")
    res = subprocess.run(cmd, cwd=BASE_DIR, text=True, capture_output=True)
    if res.stdout:
        print(res.stdout.strip())
    if res.returncode != 0:
        err = res.stderr or ""
        if "HTTP Error 403" in err:
            print("\n[!] ERROR: Riot API Key expired (403 Forbidden).")
            print("    -> Regenerate key at https://developer.riotgames.com/ and update config.local.py")
        else:
            print(f"\n[!] Step failed with exit code {res.returncode}:\n{err}")
        return False
    return True


_cfg_path = BASE_DIR / "config.local.py"
_default_role = "ALL"
if _cfg_path.exists():
    _spec = importlib.util.spec_from_file_location("config_local", _cfg_path)
    _cfg = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_cfg)
    _default_role = getattr(_cfg, "DEFAULT_ROLE", "ALL")

def main():
    parser = argparse.ArgumentParser(description="One-Click End-to-End LoL Telemetry Pipeline Runner")
    parser.add_argument("--limit", type=int, default=1, help="Number of recent matches for teamfight_analyzer (default: 1)")
    parser.add_argument("--role", default="TOP", choices=["ALL", "TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"], help="Role filter for aggregator & heatmap")
    parser.add_argument("--champion", default="ALL", help="Champion filter for aggregator & heatmap (e.g., Jax, Olaf)")
    parser.add_argument("--queue", default="SOLO", choices=["SOLO", "FLEX", "RANKED", "ALL"], help="Queue filter: SOLO(420), FLEX(440), RANKED(420+440), ALL (default: SOLO)")
    parser.add_argument("--set-key", default="", help="Update RIOT_API_KEY in config.local.py before running")
    parser.add_argument("--skip-fetch", action="store_true", help="Skip online API fetch and run offline analysis on cached raw_json")
    args = parser.parse_args()
    if args.set_key:
        update_local_api_key(args.set_key)

    py = sys.executable

    if not args.skip_fetch:
        if not run_step([py, "recap.py", "--queue", args.queue], "1/4 Fetching & Building Timeline Recap"):
            sys.exit(1)
    else:
        print("\n[STEP 1/4] Skipped online API fetch (--skip-fetch enabled).")

    if not run_step([py, "teamfight_analyzer.py", "--limit", str(args.limit), "--queue", args.queue], "2/4 Clustering Teamfights & Pre-Objective Deaths"):
        sys.exit(1)

    if not run_step([py, "season_aggregator.py", "--role", args.role, "--champion", args.champion, "--queue", args.queue], "3/4 Aggregating Cross-Match Metrics"):
        sys.exit(1)

    if not run_step([py, "heatmap.py", "--role", args.role, "--champion", args.champion, "--queue", args.queue], "4/4 Generating Summoner's Rift Death Heatmap"):
        sys.exit(1)

    latest_recap = sorted(OUT_DIR.glob("recap_*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
    latest_tf    = sorted(OUT_DIR.glob("teamfight_*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
    latest_svg   = sorted(OUT_DIR.glob("heatmap_*.svg"), key=lambda p: p.stat().st_mtime, reverse=True)

    print(f"\n{'#' * 55}\nALL PIPELINE STAGES COMPLETED SUCCESSFULLY\n{'#' * 55}")
    if latest_recap:
        print(f"- Latest Recap     : {latest_recap[0].name}")
    if latest_tf:
        print(f"- Latest Teamfight : {latest_tf[0].name}")
    if latest_svg:
        print(f"- Latest Heatmap   : {latest_svg[0].name} (Open in browser to inspect)")


if __name__ == "__main__":
    main()
