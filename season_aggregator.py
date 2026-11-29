import argparse
import json
import subprocess
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from item_dict import LEGENDARY_ITEMS
from report_storage import save_report

BASE_DIR  = Path(__file__).resolve().parent
RAW_DIR   = BASE_DIR / "raw_json"
OUT_DIR   = BASE_DIR / "reports"
GAME_NAME = "HungMaauMongGun"


def fmt_min_sec(sec: float | int | None) -> str:
    if sec is None or sec <= 0:
        return "N/A"
    s = int(round(sec))
    return f"{s // 60:02d}:{s % 60:02d}"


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
    parser = argparse.ArgumentParser(description="Cross-match Season Aggregator & Win-Correlation Analyzer")
    parser.add_argument("--role", default="ALL", choices=["ALL", "TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"], help="Filter by teamPosition")
    parser.add_argument("--champion", default="ALL", help="Filter by champion name (e.g., Jax, Olaf, Gwen)")
    parser.add_argument("--queue", default="SOLO", choices=["SOLO", "FLEX", "RANKED", "ALL"], help="Queue filter (default: SOLO)")
    args = parser.parse_args()
    role_filter  = args.role.upper()
    champ_filter = args.champion.strip().lower()
    allowed_q = ALLOWED_QUEUES[args.queue]

    info_files = sorted(RAW_DIR.glob("*_info.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    records = []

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
        tl   = json.loads(f_tl.read_text(encoding="utf-8-sig"))["info"]
        participants = info["participants"]

        me = next((p for p in participants if p.get("riotIdGameName") == GAME_NAME), None)
        if not me:
            continue

        pos = (me.get("teamPosition") or "UNKNOWN").upper()
        if role_filter != "ALL" and pos != role_filter:
            continue

        champ_name = me["championName"]
        if champ_filter != "all" and champ_name.lower() != champ_filter:
            continue

        opp = next((p for p in participants if p["teamId"] != me["teamId"] and p.get("teamPosition") == me.get("teamPosition")), None)
        my_pid  = str(me["participantId"])
        opp_pid = str(opp["participantId"]) if opp else None
        frames  = tl["frames"]

        cs_diff_10 = g_diff_10 = cs_diff_15 = g_diff_15 = None
        if len(frames) > 10 and opp_pid and opp_pid in frames[10]["participantFrames"]:
            m10, o10 = frames[10]["participantFrames"][my_pid], frames[10]["participantFrames"][opp_pid]
            cs_diff_10 = (m10["minionsKilled"] + m10["jungleMinionsKilled"]) - (o10["minionsKilled"] + o10["jungleMinionsKilled"])
            g_diff_10  = m10["totalGold"] - o10["totalGold"]
        if len(frames) > 15 and opp_pid and opp_pid in frames[15]["participantFrames"]:
            m15, o15 = frames[15]["participantFrames"][my_pid], frames[15]["participantFrames"][opp_pid]
            cs_diff_15 = (m15["minionsKilled"] + m15["jungleMinionsKilled"]) - (o15["minionsKilled"] + o15["jungleMinionsKilled"])
            g_diff_15  = m15["totalGold"] - o15["totalGold"]

        first_item_sec = None
        danger_deaths = 0
        pre_obj_deaths = 0
        death_ms_list = []

        for frame in frames:
            for ev in frame["events"]:
                if ev["type"] == "ITEM_PURCHASED" and ev["participantId"] == me["participantId"] and first_item_sec is None:
                    if int(ev["itemId"]) in LEGENDARY_ITEMS:
                        first_item_sec = round(ev["timestamp"] / 1000)
                elif ev["type"] == "CHAMPION_KILL" and ev.get("victimId") == me["participantId"]:
                    death_ms_list.append(ev["timestamp"])
                    if 780 <= (ev["timestamp"] // 1000) <= 870:
                        danger_deaths += 1
                elif ev["type"] == "ELITE_MONSTER_KILL":
                    for d_ms in death_ms_list:
                        if 0 <= (ev["timestamp"] - d_ms) <= 45000:
                            pre_obj_deaths += 1

        team_kills = sum(p["kills"] for p in participants if p["teamId"] == me["teamId"])
        kp = round(((me["kills"] + me["assists"]) / team_kills) * 100, 1) if team_kills else 0.0
        tot_cs = me["totalMinionsKilled"] + me["neutralMinionsKilled"]
        cs_min = round(tot_cs / (info["gameDuration"] / 60), 1)

        records.append({
            "match_id": match_id, "champion": champ_name, "role": pos, "win": bool(me["win"]),
            "kills": me["kills"], "deaths": me["deaths"], "assists": me["assists"], "kp": kp, "cs_min": cs_min,
            "cs_diff_10": cs_diff_10, "gold_diff_10": g_diff_10, "cs_diff_15": cs_diff_15, "gold_diff_15": g_diff_15,
            "first_item_sec": first_item_sec, "danger_deaths": danger_deaths, "pre_obj_deaths": pre_obj_deaths,
            "control_wards": me["visionWardsBoughtInGame"],
        })

    champ_label = records[0]["champion"] if (champ_filter != "all" and records) else args.champion
    if not records:
        print(f"No cached matches matched Role={role_filter}, Champion={champ_label}")
        return

    total = len(records)
    wins  = sum(1 for r in records if r["win"])
    losses = total - wins
    wr = round((wins / total) * 100, 1)

    report = [
        f"# EUW Season Aggregator Report [Role: {role_filter} | Champion: {champ_label}] ({datetime.now().strftime('%Y-%m-%d %H:%M')})",
        f"- **Filters**: Role = **{role_filter}**, Champion = **{champ_label}** | **Matches Analyzed**: **{total}** ({wins}W / {losses}L | Win Rate: **{wr}%**)",
        "",
        "## 1. Champion Pool Performance & Laning Summary",
        "| Champion | Role | Games | Win Rate | Avg KDA | Avg KP% | Avg CS/m | 10m Gold Diff | 15m CS Diff | Avg 1st Item |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]

    by_champ = defaultdict(list)
    for r in records:
        by_champ[r["champion"]].append(r)

    for champ, items in sorted(by_champ.items(), key=lambda x: len(x[1]), reverse=True):
        cnt = len(items)
        w = sum(1 for x in items if x["win"])
        r_tag = "/".join(sorted({x["role"] for x in items}))
        avg_k = round(sum(x["kills"] for x in items) / cnt, 1)
        avg_d = round(sum(x["deaths"] for x in items) / cnt, 1)
        avg_a = round(sum(x["assists"] for x in items) / cnt, 1)
        avg_kp = round(sum(x["kp"] for x in items) / cnt, 1)
        avg_cs = round(sum(x["cs_min"] for x in items) / cnt, 1)

        g10_vals = [x["gold_diff_10"] for x in items if x["gold_diff_10"] is not None]
        g10_str = f"{round(sum(g10_vals)/len(g10_vals)):+d}" if g10_vals else "N/A"

        cs15_vals = [x["cs_diff_15"] for x in items if x["cs_diff_15"] is not None]
        cs15_str = f"{round(sum(cs15_vals)/len(cs15_vals), 1):+.1f}" if cs15_vals else "N/A"

        it_vals = [x["first_item_sec"] for x in items if x["first_item_sec"] is not None]
        it_str = fmt_min_sec(sum(it_vals) / len(it_vals)) if it_vals else "N/A"

        report.append(f"| **{champ}** | {r_tag} | {cnt} ({w}W-{cnt-w}L) | {round(w/cnt*100,1)}% | {avg_k}/{avg_d}/{avg_a} | {avg_kp}% | {avg_cs} | {g10_str} | {cs15_str} | {it_str} |")

    report.extend([
        "",
        "## 2. Win vs Loss Key Metric Correlation",
        f"| Metric | WIN Avg ({wins} games) | LOSS Avg ({losses} games) | Delta (Win - Loss) | Impact Signal |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ])

    win_set  = [r for r in records if r["win"]]
    loss_set = [r for r in records if not r["win"]]

    def avg_prop(subset, key):
        vals = [r[key] for r in subset if r[key] is not None]
        return round(sum(vals) / len(vals), 2) if vals else None

    metric_defs = [
        ("10m Gold Diff", "gold_diff_10", "g", False),
        ("15m Gold Diff", "gold_diff_15", "g", False),
        ("15m CS Diff", "cs_diff_15", " cs", False),
        ("1st Legendary Item Time", "first_item_sec", "s", True),
        ("Total Deaths / Game", "deaths", "", True),
        ("13:00-14:30 Window Deaths", "danger_deaths", "", True),
        ("Pre-Objective Deaths (<45s)", "pre_obj_deaths", "", True),
        ("Kill Participation (KP%)", "kp", "%", False),
        ("Control Wards Bought", "control_wards", "", False),
    ]

    for label, key, unit, lower_better in metric_defs:
        wv, lv = avg_prop(win_set, key), avg_prop(loss_set, key)
        w_disp = "N/A" if wv is None else (fmt_min_sec(wv) if key == "first_item_sec" else f"{wv}{unit}")
        l_disp = "N/A" if lv is None else (fmt_min_sec(lv) if key == "first_item_sec" else f"{lv}{unit}")
        if wv is not None and lv is not None:
            diff = round(wv - lv, 1)
            diff_str = f"{diff:+.1f}{unit}"
            better = (diff < 0) if lower_better else (diff > 0)
            worse  = (diff > 0) if lower_better else (diff < 0)
            signal = ("Strong Positive (Lower in Wins)" if lower_better else "Strong Positive (Higher in Wins)") if better else ("Inverse / Noisy" if worse else "Neutral")
        else:
            diff_str, signal = "N/A", "Need Both W & L Data"
        report.append(f"| **{label}** | {w_disp} | {l_disp} | {diff_str} | {signal} |")

    report.extend([
        "",
        "## 3. Cached Match Ledger",
        "| Match ID | Role | Result | Champion | KDA | 15m Gold Diff | 1st Item | Pre-Obj Deaths |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ])
    for r in records:
        res_str = "WIN" if r["win"] else "LOSS"
        g15_str = f"{r['gold_diff_15']:+d}" if r["gold_diff_15"] is not None else "-"
        report.append(f"| {r['match_id']} | {r['role']} | **{res_str}** | {r['champion']} | {r['kills']}/{r['deaths']}/{r['assists']} | {g15_str} | {fmt_min_sec(r['first_item_sec'])} | {r['pre_obj_deaths']} |")

    final_text = "\n".join(report)
    safe_champ = champ_label.replace(" ", "")
    save_path  = save_report(BASE_DIR, f"season_summary_{role_filter}_{safe_champ}.md", final_text)
    copy_to_clipboard(final_text)
    print(f">>> Filtered (Role={role_filter}, Champion={champ_label}) report saved to: {save_path}")


if __name__ == "__main__":
    main()
