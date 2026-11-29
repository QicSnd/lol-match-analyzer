import json
import sys
import time
import subprocess
import urllib.request
from datetime import datetime
from pathlib import Path
from item_dict import ALL_ITEMS

try:
    import config_local as cfg
except ImportError:
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("cfg", Path(__file__).parent / "config.local.py")
        cfg = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cfg)
    except Exception:
        print("[Error] Missing config.local.py! Copy config.example.py to config.local.py and set your API key.")
        sys.exit(1)

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR  = BASE_DIR / "raw_json"
OUT_DIR  = BASE_DIR / "reports"
RAW_DIR.mkdir(parents=True, exist_ok=True)
OUT_DIR.mkdir(parents=True, exist_ok=True)

BASE_URL = f"https://{cfg.REGION_ROUTING}.api.riotgames.com"
HEADERS  = {"X-Riot-Token": cfg.RIOT_API_KEY}


def api_get(url: str) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def copy_to_clipboard(text: str) -> bool:
    for cmd in (["clip.exe"], ["pbcopy"], ["xclip", "-selection", "clipboard"]):
        try:
            subprocess.run(cmd, input=text.encode("utf-8"), check=True)
            return True
        except Exception:
            continue
    return False


def get_map_zone(x: int | None, y: int | None) -> str:
    if x is None or y is None:
        return "Unknown"
    if x < 4500 and y > 9500:
        return "Top Lane"
    if x > 9500 and y < 4500:
        return "Bot Lane"
    if abs(x - y) < 2200:
        return "Mid Lane"
    if x < 7000 and y > 7000 and 12500 < (x + y) < 16500:
        return "Top River / Baron Pit"
    if x > 7000 and y < 7000 and 12500 < (x + y) < 16500:
        return "Bot River / Dragon Pit"
    if x < 7500 and y < 7500:
        return "Blue Jungle / Base"
    if x > 7500 and y > 7500:
        return "Red Jungle / Base"
    return f"Jungle({x},{y})"


def get_cached_match(match_id: str) -> tuple[dict, dict]:
    info_file = RAW_DIR / f"{match_id}_info.json"
    tl_file   = RAW_DIR / f"{match_id}_timeline.json"

    if info_file.exists() and tl_file.exists():
        print(f"  [Cache Hit] Loading {match_id} from local raw_json")
        info_obj = json.loads(info_file.read_text(encoding="utf-8"))
        tl_obj   = json.loads(tl_file.read_text(encoding="utf-8"))
    else:
        print(f"  [API Fetch] Downloading {match_id} to raw_json...")
        info_obj = api_get(f"{BASE_URL}/lol/match/v5/matches/{match_id}")
        tl_obj   = api_get(f"{BASE_URL}/lol/match/v5/matches/{match_id}/timeline")
        info_file.write_text(json.dumps(info_obj, separators=(",", ":")), encoding="utf-8")
        tl_file.write_text(json.dumps(tl_obj, separators=(",", ":")), encoding="utf-8")
        time.sleep(0.6)

    return info_obj["info"], tl_obj["info"]


def main():
    acc = api_get(f"{BASE_URL}/riot/account/v1/accounts/by-riot-id/{cfg.RIOT_GAME_NAME}/{cfg.RIOT_TAG_LINE}")
    puuid = acc["puuid"]
    match_ids = api_get(f"{BASE_URL}/lol/match/v5/matches/by-puuid/{puuid}/ids?queue=420&start=0&count={cfg.MATCH_COUNT}")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    report = [f"# EUW Ranked Deep Timeline Report ({now_str})", ""]

    for mid in match_ids:
        info, tl = get_cached_match(mid)
        participants = info["participants"]

        me  = next((p for p in participants if p["puuid"] == puuid), participants[0])
        opp = next((p for p in participants if p["teamId"] != me["teamId"] and p.get("teamPosition") == me.get("teamPosition")), None)

        ally_roster, enemy_roster = [], []
        pid_champ = {}
        for p in participants:
            pid_champ[str(p["participantId"])] = p["championName"]
            tag = f"{p['championName']}({p['kills']}/{p['deaths']}/{p['assists']})"
            (ally_roster if p["teamId"] == me["teamId"] else enemy_roster).append(tag)

        my_pid  = str(me["participantId"])
        opp_pid = str(opp["participantId"]) if opp else None
        frames  = tl["frames"]

        table = [
            "| Timestamp | CS (Jungle) | CS Diff | Total Gold | Gold Diff | Level |",
            "| :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
        for minute in (5, 10, 15, 20, 25, 30):
            if len(frames) <= minute:
                break
            pf = frames[minute]["participantFrames"]
            my_f = pf[my_pid]
            my_cs = my_f["minionsKilled"] + my_f["jungleMinionsKilled"]
            if opp_pid and opp_pid in pf:
                opp_f = pf[opp_pid]
                opp_cs = opp_f["minionsKilled"] + opp_f["jungleMinionsKilled"]
                cs_diff = my_cs - opp_cs
                g_diff  = my_f["totalGold"] - opp_f["totalGold"]
                table.append(
                    f"| {minute}m | {my_cs} (Jng {my_f['jungleMinionsKilled']}) | {cs_diff:+d} | "
                    f"{my_f['totalGold']} | {g_diff:+d} | Lv.{my_f['level']} vs Lv.{opp_f['level']} |"
                )
            else:
                table.append(f"| {minute}m | {my_cs} (Jng {my_f['jungleMinionsKilled']}) | - | {my_f['totalGold']} | - | Lv.{my_f['level']} |")

        deaths, items = [], []
        for frame in frames:
            for ev in frame["events"]:
                sec = ev["timestamp"] // 1000
                ts  = f"{sec // 60:02d}:{sec % 60:02d}"

                if ev["type"] == "CHAMPION_KILL" and ev.get("victimId") == me["participantId"]:
                    killer = pid_champ.get(str(ev.get("killerId")), "Turret/Monster")
                    assists = [pid_champ.get(str(a), "?") for a in ev.get("assistingParticipantIds", [])]
                    assist_str = f" + Assist({', '.join(assists)})" if assists else " (Solo Death)"
                    pos = ev.get("position", {})
                    zone = get_map_zone(pos.get("x"), pos.get("y"))
                    deaths.append(f"- **[{ts}]** at [{zone}] killed by **{killer}**{assist_str}")

                if ev["type"] == "ITEM_PURCHASED" and ev.get("participantId") == me["participantId"]:
                    iid = int(ev["itemId"])
                    if iid not in (2003, 2031):
                        items.append(f"{ts}({ALL_ITEMS.get(iid, f'ItemID:{iid}')})")

        team_kills = sum(p["kills"] for p in participants if p["teamId"] == me["teamId"])
        team_dmg   = sum(p["totalDamageDealtToChampions"] for p in participants if p["teamId"] == me["teamId"])
        kp         = round(((me["kills"] + me["assists"]) / team_kills) * 100, 1) if team_kills else 0.0
        dmg_share  = round((me["totalDamageDealtToChampions"] / team_dmg) * 100, 1) if team_dmg else 0.0

        dur_min = round(info["gameDuration"] / 60, 1)
        tot_cs  = me["totalMinionsKilled"] + me["neutralMinionsKilled"]
        cs_min  = round(tot_cs / (info["gameDuration"] / 60), 1)
        unspent = me["goldEarned"] - me["goldSpent"]
        res     = "WIN" if me["win"] else "LOSS"
        opp_name = opp["championName"] if opp else "Unknown"

        report.extend([
            f"## [{res}] {me['championName']} vs {opp_name} ({dur_min}m | {mid})",
            f"- **Ally Team**: {' | '.join(ally_roster)}",
            f"- **Enemy Team**: {' | '.join(enemy_roster)}",
            f"- **Overview**: KDA {me['kills']}/{me['deaths']}/{me['assists']} (KP {kp}%) | CS {tot_cs} ({cs_min}/m, Jng {me['neutralMinionsKilled']}) | Gold {me['goldEarned']} (Unspent {unspent})",
            f"- **Combat & Objectives**: Champ Dmg {me['totalDamageDealtToChampions']} ({dmg_share}%) | Taken {me['totalDamageTaken']} / Mitigated {me['damageSelfMitigated']} | Turret Dmg {me['damageDealtToTurrets']} (Turrets {me['turretKills']}) | CC Score {me['timeCCingOthers']}",
            f"- **Vision**: Vision Score {me['visionScore']} | Wards Placed {me['wardsPlaced']} / Killed {me['wardsKilled']} / Control Wards {me['visionWardsBoughtInGame']}",
            "",
            "**1. 5-Minute Progression Table**",
            *table,
            "",
            "**2. Item Purchase Timeline**",
            "- " + (" -> ".join(items) if items else "None"),
            "",
            "**3. Death Log (Time / Zone / Killer)**",
            *(deaths if deaths else ["- 0 Deaths"]),
            "",
            "---",
            "",
        ])

    final_text = "\n".join(report)
    save_path  = OUT_DIR / f"recap_{datetime.now().strftime('%Y%m%d_%H%M')}.md"
    save_path.write_text(final_text, encoding="utf-8")
    copied = copy_to_clipboard(final_text)

    print(f"\n>>> Report archived to: {save_path}")
    if copied:
        print(">>> Clean Markdown copied to clipboard. Press Ctrl+V to paste!")


if __name__ == "__main__":
    main()