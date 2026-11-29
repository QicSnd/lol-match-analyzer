import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.local.py"
DEFAULT_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LoLMatchAnalyzer/1.0"


def update_local_api_key(new_key: str) -> str:
    new_key = new_key.strip().strip('"').strip("'")
    if not new_key.startswith("RGAPI-") or not new_key.isascii() or len(new_key) < 20:
        raise ValueError("Invalid Riot API Key format. It must start with 'RGAPI-'.")

    if CONFIG_PATH.exists():
        content = CONFIG_PATH.read_text(encoding="utf-8-sig")
        pattern = r'^(\s*RIOT_API_KEY\s*=\s*)["\'].*?["\']'
        if re.search(pattern, content, flags=re.MULTILINE):
            content = re.sub(pattern, f'\\1"{new_key}"', content, flags=re.MULTILINE)
        else:
            content = content.rstrip() + f'\nRIOT_API_KEY = "{new_key}"\n'
    else:
        content = f'RIOT_API_KEY = "{new_key}"\n'

    CONFIG_PATH.write_text(content, encoding="utf-8")
    print(f"[+] Updated RIOT_API_KEY in: {CONFIG_PATH}")
    return new_key


def api_get_json(url: str, headers: dict, timeout: int = 15):
    req_headers = dict(headers)
    req_headers.setdefault("User-Agent", DEFAULT_UA)

    while True:
        req = urllib.request.Request(url, headers=req_headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait_sec = int(e.headers.get("Retry-After", "5"))
                print(f"[!] Rate limited (HTTP 429). Waiting {wait_sec}s before retry...")
                time.sleep(wait_sec + 1)
                continue
            if e.code in (401, 403):
                print("\n[!] Riot API Key expired or rejected (HTTP 403 Forbidden).")
                print("    Generate a new key at: https://developer.riotgames.com/")
                try:
                    new_key = input("    Paste new RGAPI-... key and press Enter (or Enter to abort): ").strip()
                except EOFError:
                    new_key = ""
                if not new_key:
                    raise SystemExit("[Abort] No new key provided.")
                updated = update_local_api_key(new_key)
                req_headers["X-Riot-Token"] = updated
                headers["X-Riot-Token"] = updated
                continue
            raise
