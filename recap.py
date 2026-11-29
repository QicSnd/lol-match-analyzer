import argparse
import json
import sys
import time
import subprocess
import urllib.request
from datetime import datetime
from pathlib import Path
from item_dict import ALL_ITEMS
from api_key_manager import api_get
from report_storage import save_report_json

try:
    import config_local as cfg
except ImportError:
    import importlib.util
    spec = importlib.util.spec_from_file_location("cfg", Path(__file__).parent / "config.local.py")
    if spec is None or spec.loader is None:
        print("[Error] Missing config.local.py! Copy config.example.py to config.local.py and set your API key.")
        sys.exit(1)
    cfg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cfg)

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR  = BASE_DIR / "raw_json"
OUT_DIR  = BASE_DIR / "reports"
RAW_DIR.mkdir(parents=True, exist_ok=True)
OUT_DIR.mkdir(parents=True, exist_ok=True)

BASE_URL = f"https://{cfg.REGION_ROUTING}.api.riotgames.com"
HEADERS  = {"X-Riot-Token": cfg.RIOT_API_KEY, "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LoLMatchAnalyzer/1.0"}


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


def get_cached_match(match_id: str) -> tuple[dict | None, dict | None]:
    remake_flag = RAW_DIR / f"{match_id}.remake"
    if remake_flag.exists():
        print(f"  [Skip Remake] {match_id} (cached remake marker)")
        return None, None

    info_file = RAW_DIR / f"{match_id}_info.json"
    tl_file   = RAW_DIR / f"{match_id}_timeline.json"

    if info_file.exists() and tl_file.exists():
        print(f"  [Cache Hit] Loading {match_id} from local raw_json")
        info_obj = json.loads(info_file.read_text(encoding="utf-8-sig"))
        tl_obj   = json.loads(tl_file.read_text(encoding="utf-8-sig"))
    else:
        print(f"  [API Fetch] Downloading {match_id} to raw_json...")
        info_obj = api_get(f"{BASE_URL}/lol/match/v5/matches/{match_id}")
        dur = info_obj.get("info", {}).get("gameDuration", 0)
        if dur < 300:
            print(f"  [Drop Remake] {match_id} ({dur}s < 300s) - skipped timeline & JSON save")
            remake_flag.touch()
            return None, None
        tl_obj   = api_get(f"{BASE_URL}/lol/match/v5/matches/{match_id}/timeline")
        info_file.write_text(json.dumps(info_obj, separators=(",", ":")), encoding="utf-8")
        tl_file.write_text(json.dumps(tl_obj, separators=(",", ":")), encoding="utf-8")
        time.sleep(0.6)

    return info_obj["info"], tl_obj["info"]


def main():
    parser = argparse.ArgumentParser(description="Riot Match-V5 Timeline Recap Generator")
    parser.add_argument("--queue", default="SOLO", choices=["SOLO", "FLEX", "RANKED", "ALL"], help="Queue filter (default: SOLO)")
    parser.add_argument("--count", type=int, default=getattr(cfg, "MATCH_COUNT", 3), help="Number of matches to fetch")
    args = parser.parse_args()

    acc = api_get(f"{BASE_URL}/riot/account/v1/accounts/by-riot-id/{cfg.RIOT_GAME_NAME}/{cfg.RIOT_TAG_LINE}")
    puuid = acc["puuid"]
    q_param = {"SOLO": "queue=420&", "FLEX": "queue=440&", "RANKED": "type=ranked&", "ALL": ""}[args.queue]
    match_ids = api_get(f"{BASE_URL}/lol/match/v5/matches/by-puuid/{puuid}/ids?{q_param}start=0&count={args.count}")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    report = [f"# EUW Ranked Deep Timeline Report ({now_str})", ""]

    for mid in match_ids:
        info, tl = get_cached_match(mid)
        if info is None or tl is None or info.get("gameDuration", 0) < 300:
            continue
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

        combat_log = []
        item_stack = []  # (item_id, formatted_str)
        k_cnt, d_cnt, a_cnt = 0, 0, 0

        for frame in frames:
            for ev in frame["events"]:
                sec = ev["timestamp"] // 1000
                ts  = f"{sec // 60:02d}:{sec % 60:02d}"
                etype = ev["type"]

                if etype == "CHAMPION_KILL":
                    victim_id = ev.get("victimId")
                    killer_id = ev.get("killerId")
                    assists_ids = ev.get("assistingParticipantIds", [])
                    pos = ev.get("position", {})
                    zone = get_map_zone(pos.get("x"), pos.get("y"))

                    if killer_id == me["participantId"]:
                        k_cnt += 1
                        victim_name = pid_champ.get(str(victim_id), "Unknown")
                        solo_tag = " (Solo Kill)" if not assists_ids else ""
                        combat_log.append(f"- **[{ts}] [KILL {k_cnt}/{d_cnt}/{a_cnt}]** at [{zone}] killed **{victim_name}**{solo_tag}")
                    elif me["participantId"] in assists_ids:
                        a_cnt += 1
                        victim_name = pid_champ.get(str(victim_id), "Unknown")
                        killer_name = pid_champ.get(str(killer_id), "Ally")
                        combat_log.append(f"- **[{ts}] [ASSIST {k_cnt}/{d_cnt}/{a_cnt}]** at [{zone}] assisted **{killer_name}** on **{victim_name}**")
                    elif victim_id == me["participantId"]:
                        d_cnt += 1
                        killer_name = pid_champ.get(str(killer_id), "Turret/Monster")
                        assists = [pid_champ.get(str(a), "?") for a in assists_ids]
                        assist_str = f" + Assist({', '.join(assists)})" if assists else " (Solo Death)"
                        combat_log.append(f"- **[{ts}] [DEATH {k_cnt}/{d_cnt}/{a_cnt}]** at [{zone}] killed by **{killer_name}**{assist_str}")

                elif etype == "ITEM_PURCHASED" and ev.get("participantId") == me["participantId"]:
                    iid = int(ev["itemId"])
                    if iid not in (2003, 2031):
                        item_stack.append((iid, f"{ts}({ALL_ITEMS.get(iid, f'ItemID:{iid}')})"))

                elif etype == "ITEM_UNDO" and ev.get("participantId") == me["participantId"]:
                    undone_id = int(ev.get("beforeId", 0))
                    if undone_id != 0:
                        for idx in range(len(item_stack) - 1, -1, -1):
                            if item_stack[idx][0] == undone_id:
                                item_stack.pop(idx)
                                break

        items = [x[1] for x in item_stack]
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
            "**2. Item Purchase Timeline (Undo-Filtered)**",
            "- " + (" -> ".join(items) if items else "None"),
            "",
            "**3. Personal Combat Timeline (Kills / Assists / Deaths)**",
            *(combat_log if combat_log else ["- 0 Kills/Deaths/Assists"]),
            "",
            "---",
            "",
        ])

    final_text = "\n".join(report)
    save_path  = save_report(BASE_DIR, "recap.md", final_text)
    copied = copy_to_clipboard(final_text)

    print(f"\n>>> Report archived to: {save_path}")
    if copied:
        print(">>> Clean Markdown copied to clipboard. Press Ctrl+V to paste!")


if __name__ == "__main__":
    main()
