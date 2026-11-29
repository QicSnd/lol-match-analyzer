import argparse
import json
import subprocess
from datetime import datetime
from pathlib import Path
from item_dict import LEGENDARY_ITEMS
from report_storage import save_report

BASE_DIR  = Path(__file__).resolve().parent
RAW_DIR   = BASE_DIR / "raw_json"
OUT_DIR   = BASE_DIR / "reports"
GAME_NAME = "HungMaauMongGun"


def fmt_sec(ms: int) -> str:
    sec = ms // 1000
    return f"{sec // 60:02d}:{sec % 60:02d}"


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


def copy_to_clipboard(text: str) -> bool:
    for cmd in (["clip.exe"], ["pbcopy"], ["xclip", "-selection", "clipboard"]):
        try:
            subprocess.run(cmd, input=text.encode("utf-8"), check=True)
            return True
        except Exception:
            continue
    return False


ALLOWED_QUEUES = {"SOLO": {420}, "FLEX": {440}, "RANKED": {420, 440}, "ALL": None}

def main():
    parser = argparse.ArgumentParser(description="Offline Teamfight, Objective & Item-Spike Analyzer")
    parser.add_argument("--limit", type=int, default=3, help="Number of most recent cached matches to analyze")
    parser.add_argument("--queue", default="SOLO", choices=["SOLO", "FLEX", "RANKED", "ALL"], help="Queue filter (default: SOLO)")
    args = parser.parse_args()

    info_files = sorted(RAW_DIR.glob("*_info.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    allowed_q = ALLOWED_QUEUES[args.queue]
    matched_count = 0
    if not info_files:
        print(f"No cached JSON files found in {RAW_DIR}. Run recap.py first.")
        return

    report = [f"# EUW Teamfight, Objective & Item-Spike Report ({datetime.now().strftime('%Y-%m-%d %H:%M')})", ""]

    for f_info in info_files:
        match_id = f_info.name.replace("_info.json", "")
        f_tl = RAW_DIR / f"{match_id}_timeline.json"
        if not f_tl.exists():
            continue

        info = json.loads(f_info.read_text(encoding="utf-8-sig"))["info"]
        if info.get("gameDuration", 0) < 300:
            continue
        if allowed_q is not None and info.get("queueId") not in allowed_q:
            continue
        if matched_count >= args.limit:
            break
        matched_count += 1
        tl   = json.loads(f_tl.read_text(encoding="utf-8-sig"))["info"]
        participants = info["participants"]

        me  = next((p for p in participants if p.get("riotIdGameName") == GAME_NAME), participants[0])
        opp = next((p for p in participants if p["teamId"] != me["teamId"] and p.get("teamPosition") == me.get("teamPosition")), None)

        pid_champ = {str(p["participantId"]): p["championName"] for p in participants}
        pid_team  = {str(p["participantId"]): p["teamId"] for p in participants}

        my_first_ms, opp_first_ms = None, None
        my_first_str, opp_first_str = "None", "None"
        all_kills, objectives = [], []

        for frame in tl["frames"]:
            for ev in frame["events"]:
                etype = ev["type"]
                if etype == "ITEM_PURCHASED":
                    iid = int(ev["itemId"])
                    if iid in LEGENDARY_ITEMS:
                        if ev["participantId"] == me["participantId"] and my_first_ms is None:
                            my_first_ms = ev["timestamp"]
                            my_first_str = f"{LEGENDARY_ITEMS[iid]} at {fmt_sec(my_first_ms)}"
                        if opp and ev["participantId"] == opp["participantId"] and opp_first_ms is None:
                            opp_first_ms = ev["timestamp"]
                            opp_first_str = f"{LEGENDARY_ITEMS[iid]} at {fmt_sec(opp_first_ms)}"

                elif etype == "CHAMPION_KILL":
                    all_kills.append(ev)

                elif etype == "ELITE_MONSTER_KILL":
                    ts = fmt_sec(ev["timestamp"])
                    mtype = ev["monsterType"] + (f" ({ev['monsterSubType']})" if ev.get("monsterSubType") else "")
                    side = "ALLY" if ev["killerTeamId"] == me["teamId"] else "ENEMY"
                    killer = pid_champ.get(str(ev.get("killerId")), "Unknown")

                    pre_death = ""
                    for k in all_kills:
                        if k.get("victimId") == me["participantId"] and 0 <= (ev["timestamp"] - k["timestamp"]) <= 45000:
                            pre_death = f" [!] You died {(ev['timestamp'] - k['timestamp']) // 1000}s before spawn/take"
                    objectives.append(f"- **[{ts}]** [{side}] **{mtype}** secured by {killer}{pre_death}")

        if my_first_ms is not None and opp_first_ms is not None:
            delta_s = round((my_first_ms - opp_first_ms) / 1000)
            spike_delta = f"You completed {abs(delta_s)}s EARLIER" if delta_s <= 0 else f"You completed {delta_s}s LATER (Vulnerability Window)"
        else:
            spike_delta = "N/A"

        teamfights = []
        i = 0
        while i < len(all_kills):
            cluster = [all_kills[i]]
            j = i + 1
            while j < len(all_kills) and (all_kills[j]["timestamp"] - cluster[-1]["timestamp"]) <= 18000:
                cluster.append(all_kills[j])
                j += 1

            if len(cluster) >= 3:
                start_ts = fmt_sec(cluster[0]["timestamp"])
                end_ts   = fmt_sec(cluster[-1]["timestamp"])
                pos      = cluster[0].get("position", {})
                zone     = get_map_zone(pos.get("x"), pos.get("y"))

                ally_k, enemy_k = 0, 0
                involved = False
                my_death_pos = None

                for idx, k in enumerate(cluster, start=1):
                    if pid_team.get(str(k.get("victimId"))) != me["teamId"]:
                        ally_k += 1
                    else:
                        enemy_k += 1
                    if k.get("killerId") == me["participantId"] or me["participantId"] in k.get("assistingParticipantIds", []):
                        involved = True
                    if k.get("victimId") == me["participantId"]:
                        my_death_pos = idx

                if my_death_pos is not None:
                    status = f"Participated & Died (#{my_death_pos} death of {len(cluster)})" if involved else f"Caught/Died Early (#{my_death_pos} death, 0 KP)"
                elif involved:
                    status = "Participated & Survived"
                else:
                    status = "Absent (0 KP, Survived)"

                outcome = f"WON Fight ({ally_k}-{enemy_k})" if ally_k > enemy_k else (f"LOST Fight ({ally_k}-{enemy_k})" if ally_k < enemy_k else f"EVEN Trade ({ally_k}-{enemy_k})")
                teamfights.append(f"- **[{start_ts} - {end_ts}]** at [{zone}] | **{outcome}** | Your Status: **{status}**")
                i = j
            else:
                i += 1

        dur_min  = round(info["gameDuration"] / 60, 1)
        res      = "WIN" if me["win"] else "LOSS"
        opp_name = opp["championName"] if opp else "Unknown"

        report.extend([
            f"## [{res}] {me['championName']} vs {opp_name} ({dur_min}m | {match_id})",
            "**1. First Legendary Item Spike Comparison**",
            f"- **Your First Item**: {my_first_str}",
            f"- **Enemy {opp_name} First Item**: {opp_first_str}",
            f"- **Timing Delta**: **{spike_delta}**",
            "",
            "**2. Epic Monsters & Pre-Objective Deaths (Grubs / Herald / Dragons / Baron)**",
            *(objectives if objectives else ["- None recorded"]),
            "",
            "**3. Major Teamfight Clusters (>= 3 Kills within 18s)**",
            *(teamfights if teamfights else ["- No major >=3-kill teamfights detected"]),
            "",
            "---",
            "",
        ])

    final_text = "\n".join(report)
    save_path  = save_report(BASE_DIR, "teamfight.md", final_text)
    copy_to_clipboard(final_text)
    print(f">>> Teamfight report saved to: {save_path}")


if __name__ == "__main__":
    main()