import argparse
import json
import math
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "raw_json"
MAP_MAX = 14870.0

from heatmap_layers import collect_extra_layers
from heatmap_svg_layers import render_extra_layers
from report_storage import save_report

try:
    from config import GAME_NAME
except Exception:
    GAME_NAME = ""


def parse_queue_filter(q_arg: str) -> set[int] | None:
    q = (q_arg or "ALL").strip().upper()
    if q == "ALL":
        return None
    if q == "SOLO":
        return {420}
    if q == "FLEX":
        return {440}
    if q == "RANKED":
        return {420, 440}
    return {int(x) for x in q.split(",") if x.strip().isdigit()}


def map_to_svg(mx: float, my: float, size: int, pad: int) -> tuple[float, float]:
    plot = size - 2 * pad
    sx = pad + max(0.0, min(1.0, mx / MAP_MAX)) * plot
    sy = pad + (1.0 - max(0.0, min(1.0, my / MAP_MAX))) * plot
    return round(sx, 1), round(sy, 1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Riot Match-V5 Spatial Heatmap")
    parser.add_argument("--role", default="TOP")
    parser.add_argument("--champion", default="ALL")
    parser.add_argument("--queue", default="SOLO")
    parser.add_argument("--side", default="ALL", choices=["ALL", "BLUE", "RED"])
    args = parser.parse_args()

    role_filter = (args.role or "ALL").strip().upper()
    champ_filter = (args.champion or "ALL").strip().lower()
    allowed_q = parse_queue_filter(args.queue)
    sf = args.side.upper()

    if not RAW_DIR.exists():
        print(f"No raw_json directory at {RAW_DIR}", file=sys.stderr)
        return

    info_files = sorted(RAW_DIR.glob("*_info.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    deaths = []
    extra = {"ka": [], "wards": [], "gold": [], "split_mins": 0, "enemy_half_mins": 0}
    match_count = 0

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

        tl = json.loads(f_tl.read_text(encoding="utf-8-sig"))["info"]
        participants = info["participants"]

        me = next(
            (p for p in participants if GAME_NAME and p.get("riotIdGameName") == GAME_NAME),
            None,
        ) or participants[0]

        tid = me.get("teamId")
        if (sf == "BLUE" and tid != 100) or (sf == "RED" and tid != 200):
            continue
        pos = (me.get("teamPosition") or "UNKNOWN").upper()
        if role_filter != "ALL" and pos != role_filter:
            continue
        if champ_filter != "all" and me["championName"].lower() != champ_filter:
            continue

        match_count += 1
        pid_champ = {str(p["participantId"]): p["championName"] for p in participants}
        collect_extra_layers(tl, me, pid_champ, match_id, extra)

        for frame in tl.get("frames", []):
            for ev in frame.get("events", []):
                if ev.get("type") == "CHAMPION_KILL" and ev.get("victimId") == me["participantId"]:
                    p_obj = ev.get("position") or {}
                    x, y = p_obj.get("x"), p_obj.get("y")
                    if x is not None and y is not None:
                        sec = ev.get("timestamp", 0) // 1000
                        killer = pid_champ.get(str(ev.get("killerId")), "Unknown")
                        deaths.append({
                            "x": x, "y": y, "sec": sec,
                            "ts": f"{sec // 60:02d}:{sec % 60:02d}",
                            "champ": me["championName"],
                            "killer": killer,
                            "match_id": match_id,
                        })

    if not deaths:
        print(f"No death coordinates found for Role={role_filter}, Champion={args.champion} | Side={sf}")
        return

    size = 820
    pad = 50
    plot = size - 2 * pad
    grid_n = 28
    cell_step = MAP_MAX / grid_n
    sigma = 1150.0
    densities = [[0.0] * grid_n for _ in range(grid_n)]
    max_d = 1e-9

    for gx in range(grid_n):
        cx = (gx + 0.5) * cell_step
        for gy in range(grid_n):
            cy = (gy + 0.5) * cell_step
            val = 0.0
            for d in deaths:
                dist2 = (cx - d["x"]) ** 2 + (cy - d["y"]) ** 2
                if dist2 < (3 * sigma) ** 2:
                    val += math.exp(-dist2 / (2 * sigma * sigma))
            densities[gx][gy] = val
            if val > max_d:
                max_d = val

    total_h = size + 105
    svg = [
        f'<svg id="rift-map" xmlns="http://www.w3.org/2000/svg" width="{size}" height="{total_h}" '
        f'viewBox="0 0 {size} {total_h}" style="background:#0d1117;font-family:Segoe UI,Arial,sans-serif;user-select:none;">',
        f'<text x="{pad}" y="30" fill="#f0f6fc" font-size="18" font-weight="bold">'
        f"Summoner's Rift Combat &amp; Gold Map ({len(deaths)}D / {len(extra['ka'])}K+A across {match_count} Matches)</text>",
        f'<text x="{pad}" y="48" fill="#8b949e" font-size="12">'
        f"Filter: Role={role_filter} | Champion={args.champion} | Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}</text>",
        f'<rect x="{pad}" y="{pad + 15}" width="{plot}" height="{plot}" fill="#121a24" stroke="#30363d" stroke-width="2" rx="6"/>',
    ]

    def pt(mx: float, my: float) -> tuple[float, float]:
        sx, sy = map_to_svg(mx, my, size, pad)
        return sx, round(sy + 15, 1)

    b_x, b_y = pt(1200, 1200)
    r_x, r_y = pt(13600, 13600)
    tl_x, tl_y = pt(1600, 13200)
    br_x, br_y = pt(13200, 1600)
    baron_x, baron_y = pt(4950, 10400)
    drag_x, drag_y = pt(9850, 4450)

    svg.append(f'<polyline points="{b_x},{b_y} {tl_x},{tl_y} {r_x},{r_y}" fill="none" stroke="#1f2d3d" stroke-width="22" stroke-linecap="round" stroke-linejoin="round"/>')
    svg.append(f'<polyline points="{b_x},{b_y} {br_x},{br_y} {r_x},{r_y}" fill="none" stroke="#1f2d3d" stroke-width="22" stroke-linecap="round" stroke-linejoin="round"/>')
    svg.append(f'<line x1="{b_x}" y1="{b_y}" x2="{r_x}" y2="{r_y}" stroke="#1f2d3d" stroke-width="20" stroke-linecap="round"/>')
    svg.append(f'<line x1="{tl_x}" y1="{tl_y}" x2="{br_x}" y2="{br_y}" stroke="#132c42" stroke-width="26" stroke-linecap="round" opacity="0.85"/>')

    svg.append(f'<circle cx="{baron_x}" cy="{baron_y}" r="18" fill="#1e1b38" stroke="#8957e5" stroke-width="1.5"/>')
    svg.append(f'<text x="{baron_x}" y="{baron_y + 4}" fill="#a371f7" font-size="10" text-anchor="middle">Baron</text>')
    svg.append(f'<circle cx="{drag_x}" cy="{drag_y}" r="18" fill="#2b1a17" stroke="#da3633" stroke-width="1.5"/>')
    svg.append(f'<text x="{drag_x}" y="{drag_y + 4}" fill="#f85149" font-size="10" text-anchor="middle">Drake</text>')
    svg.append(f'<circle cx="{b_x}" cy="{b_y}" r="22" fill="#0d2847" stroke="#58a6ff" stroke-width="2"/>')
    svg.append(f'<text x="{b_x}" y="{b_y + 4}" fill="#58a6ff" font-size="10" text-anchor="middle">BLUE</text>')
    svg.append(f'<circle cx="{r_x}" cy="{r_y}" r="22" fill="#3d1418" stroke="#f85149" stroke-width="2"/>')
    svg.append(f'<text x="{r_x}" y="{r_y + 4}" fill="#f85149" font-size="10" text-anchor="middle">RED</text>')

    svg.append('<g id="layer-kde">')
    cell_px = plot / grid_n
    for gx in range(grid_n):
        for gy in range(grid_n):
            norm = densities[gx][gy] / max_d
            if norm < 0.08:
                continue
            sx, sy = pt(gx * cell_step, (gy + 1) * cell_step)
            if norm < 0.45:
                color = "#f0883e"
            elif norm < 0.75:
                color = "#da3633"
            else:
                color = "#ff2a6d"
            opacity = round(min(0.62, norm * 0.65), 2)
            svg.append(f'<rect x="{sx}" y="{sy}" width="{round(cell_px + 0.5, 1)}" height="{round(cell_px + 0.5, 1)}" fill="{color}" opacity="{opacity}" rx="4"/>')
    svg.append('</g>')

    early_cnt = mid_cnt = late_cnt = 0
    for d in deaths:
        sx, sy = pt(d["x"], d["y"])
        if d["sec"] < 600:
            dot_c = "#ffd33d"
            early_cnt += 1
        elif d["sec"] < 1200:
            dot_c = "#ff7b72"
            mid_cnt += 1
        else:
            dot_c = "#d2a8ff"
            late_cnt += 1
        svg.append(
            f'<circle cx="{sx}" cy="{sy}" r="5.5" fill="{dot_c}" stroke="#0d1117" stroke-width="1.5" opacity="0.95">'
            f'<title>[{d["ts"]}] {d["champ"]} killed by {d["killer"]} ({d["match_id"]}) @ ({d["x"]},{d["y"]})</title></circle>'
        )

    render_extra_layers(svg, extra, pt, size, pad)

    ly = size + 42
    svg.extend([
        f'<circle cx="{pad + 10}" cy="{ly}" r="6" fill="#ffd33d"/><text x="{pad + 22}" y="{ly + 4}" fill="#c9d1d9" font-size="12">Early &lt;10m ({early_cnt})</text>',
        f'<circle cx="{pad + 175}" cy="{ly}" r="6" fill="#ff7b72"/><text x="{pad + 187}" y="{ly + 4}" fill="#c9d1d9" font-size="12">Mid 10-20m ({mid_cnt})</text>',
        f'<circle cx="{pad + 345}" cy="{ly}" r="6" fill="#d2a8ff"/><text x="{pad + 357}" y="{ly + 4}" fill="#c9d1d9" font-size="12">Late &gt;20m ({late_cnt})</text>',
        f'<text x="{size - pad}" y="{ly + 4}" fill="#8b949e" font-size="11" text-anchor="end">Hover any dot in browser for details</text>',
        "</svg>",
    ])

    safe_champ = args.champion.strip().replace(" ", "")
    out_file = save_report(BASE_DIR, f"heatmap_{role_filter}_{safe_champ}.svg", "\n".join(svg))
    print(f">>> Spatial death heatmap saved to: {out_file}")
    print(f"    Phase Breakdown: Early(<10m)={early_cnt} | Mid(10-20m)={mid_cnt} | Late(>20m)={late_cnt}")


if __name__ == "__main__":
    main()