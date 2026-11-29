import argparse
import json
import math
from heatmap_layers import collect_extra_layers
from heatmap_svg_layers import render_extra_layers
from report_storage import save_report
from datetime import datetime
from pathlib import Path

BASE_DIR  = Path(__file__).resolve().parent
RAW_DIR   = BASE_DIR / "raw_json"
OUT_DIR   = BASE_DIR / "reports"
GAME_NAME = "HungMaauMongGun"
MAP_MAX   = 14870.0


def map_to_svg(x: float, y: float, size: int = 800, pad: int = 45) -> tuple[float, float]:
    plot_w = size - 2 * pad
    sx = pad + (max(0.0, min(MAP_MAX, x)) / MAP_MAX) * plot_w
    sy = size - pad - (max(0.0, min(MAP_MAX, y)) / MAP_MAX) * plot_w
    return round(sx, 1), round(sy, 1)


ALLOWED_QUEUES = {"SOLO": {420}, "FLEX": {440}, "RANKED": {420, 440}, "ALL": None}

def main():
    parser = argparse.ArgumentParser(description="Summoner's Rift Spatial Death Heatmap Generator (Zero-Dependency SVG)")
    parser.add_argument("--role", default="ALL", choices=["ALL", "TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"], help="Filter by teamPosition")
    parser.add_argument("--champion", default="ALL", help="Filter by champion name (e.g., Jax, Olaf, Gwen)")
    parser.add_argument("--queue", default="SOLO", choices=["SOLO", "FLEX", "RANKED", "ALL"], help="Queue filter (default: SOLO)")
    args = parser.parse_args()

    role_filter  = args.role.upper()
    champ_filter = args.champion.strip().lower()
    allowed_q = ALLOWED_QUEUES[args.queue]

    info_files = sorted(RAW_DIR.glob("*_info.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    deaths = []
    extra = {"ka": [], "wards": [], "gold": [], "trails": []}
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
        tl   = json.loads(f_tl.read_text(encoding="utf-8-sig"))["info"]
        participants = info["participants"]

        me = next((p for p in participants if p.get("riotIdGameName") == GAME_NAME), None)
        if not me:
            continue

        pos = (me.get("teamPosition") or "UNKNOWN").upper()
        if role_filter != "ALL" and pos != role_filter:
            continue
        if champ_filter != "all" and me["championName"].lower() != champ_filter:
            continue

        match_count += 1
        pid_champ = {str(p["participantId"]): p["championName"] for p in participants}
        collect_extra_layers(tl, me, pid_champ, match_id, extra)

        for frame in tl["frames"]:
            for ev in frame["events"]:
                if ev["type"] == "CHAMPION_KILL" and ev.get("victimId") == me["participantId"]:
                    p_obj = ev.get("position") or {}
                    x, y = p_obj.get("x"), p_obj.get("y")
                    if x is not None and y is not None:
                        sec = ev["timestamp"] // 1000
                        killer = pid_champ.get(str(ev.get("killerId")), "Unknown")
                        deaths.append({
                            "x": x, "y": y, "sec": sec,
                            "ts": f"{sec // 60:02d}:{sec % 60:02d}",
                            "champ": me["championName"],
                            "killer": killer,
                            "match_id": match_id,
                        })

    if not deaths:
        print(f"No death coordinates found for Role={role_filter}, Champion={args.champion}")
        return

    SIZE = 820
    PAD  = 50
    PLOT = SIZE - 2 * PAD

    # Build 28x28 Gaussian KDE density grid over [0, MAP_MAX]
    GRID = 28
    cell_step = MAP_MAX / GRID
    sigma = 1150.0
    densities = [[0.0] * GRID for _ in range(GRID)]
    max_d = 1e-9

    for gx in range(GRID):
        cx = (gx + 0.5) * cell_step
        for gy in range(GRID):
            cy = (gy + 0.5) * cell_step
            val = 0.0
            for d in deaths:
                dist2 = (cx - d["x"]) ** 2 + (cy - d["y"]) ** 2
                if dist2 < (3 * sigma) ** 2:
                    val += math.exp(-dist2 / (2 * sigma * sigma))
            densities[gx][gy] = val
            if val > max_d:
                max_d = val

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{SIZE}" height="{SIZE + 105}" viewBox="0 0 {SIZE} {SIZE + 105}" style="background:#0d1117;font-family:Segoe UI,Arial,sans-serif;">',
        f'<text x="{PAD}" y="30" fill="#f0f6fc" font-size="18" font-weight="bold">Summoner\'s Rift Death Heatmap ({len(deaths)} Deaths across {match_count} Matches)</text>',
        f'<text x="{PAD}" y="48" fill="#8b949e" font-size="12">Filter: Role={role_filter} | Champion={args.champion} | Generated: {datetime.now().strftime("%Y-%m-%d %H:%M")}</text>',
        f'<rect x="{PAD}" y="{PAD + 15}" width="{PLOT}" height="{PLOT}" fill="#121a24" stroke="#30363d" stroke-width="2" rx="6"/>',
    ]

    # Shift Y down by 15px for header space
    def pt(mx: float, my: float) -> tuple[float, float]:
        sx, sy = map_to_svg(mx, my, SIZE, PAD)
        return sx, round(sy + 15, 1)

    # Stylized Summoner's Rift geography (Lanes, River, Pits, Bases)
    b_x, b_y = pt(1200, 1200)
    r_x, r_y = pt(13600, 13600)
    tl_x, tl_y = pt(1600, 13200)
    br_x, br_y = pt(13200, 1600)
    baron_x, baron_y = pt(4950, 10400)
    drag_x, drag_y   = pt(9850, 4450)

    # Lanes & River
    svg.append(f'<polyline points="{b_x},{b_y} {tl_x},{tl_y} {r_x},{r_y}" fill="none" stroke="#1f2d3d" stroke-width="22" stroke-linecap="round" stroke-linejoin="round"/>')
    svg.append(f'<polyline points="{b_x},{b_y} {br_x},{br_y} {r_x},{r_y}" fill="none" stroke="#1f2d3d" stroke-width="22" stroke-linecap="round" stroke-linejoin="round"/>')
    svg.append(f'<line x1="{b_x}" y1="{b_y}" x2="{r_x}" y2="{r_y}" stroke="#1f2d3d" stroke-width="20" stroke-linecap="round"/>')
    svg.append(f'<line x1="{tl_x}" y1="{tl_y}" x2="{br_x}" y2="{br_y}" stroke="#132c42" stroke-width="26" stroke-linecap="round" opacity="0.85"/>')

    # Pits & Nexus markers
    svg.append(f'<circle cx="{baron_x}" cy="{baron_y}" r="18" fill="#1e1b38" stroke="#8957e5" stroke-width="1.5"/>')
    svg.append(f'<text x="{baron_x}" y="{baron_y + 4}" fill="#a371f7" font-size="10" text-anchor="middle">Baron</text>')
    svg.append(f'<circle cx="{drag_x}" cy="{drag_y}" r="18" fill="#2b1a17" stroke="#da3633" stroke-width="1.5"/>')
    svg.append(f'<text x="{drag_x}" y="{drag_y + 4}" fill="#f85149" font-size="10" text-anchor="middle">Drake</text>')
    svg.append(f'<circle cx="{b_x}" cy="{b_y}" r="22" fill="#0d2847" stroke="#58a6ff" stroke-width="2"/>')
    svg.append(f'<text x="{b_x}" y="{b_y + 4}" fill="#58a6ff" font-size="10" text-anchor="middle">BLUE</text>')
    svg.append(f'<circle cx="{r_x}" cy="{r_y}" r="22" fill="#3d1418" stroke="#f85149" stroke-width="2"/>')
    svg.append(f'<text x="{r_x}" y="{r_y + 4}" fill="#f85149" font-size="10" text-anchor="middle">RED</text>')

    # Render KDE Heatmap Cells
    cell_px = PLOT / GRID
    for gx in range(GRID):
        for gy in range(GRID):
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

    # Render Individual Death Coordinates (Color-coded by game phase)
    early_cnt = mid_cnt = late_cnt = 0
    for d in deaths:
        sx, sy = pt(d["x"], d["y"])
        if d["sec"] < 600:
            dot_c = "#ffd33d"   # Early (<10m): Gold/Yellow
            early_cnt += 1
        elif d["sec"] < 1200:
            dot_c = "#ff7b72"   # Mid (10-20m): Coral/Orange
            mid_cnt += 1
        else:
            dot_c = "#d2a8ff"   # Late (>20m): Purple
            late_cnt += 1
        svg.append(
            f'<circle cx="{sx}" cy="{sy}" r="5.5" fill="{dot_c}" stroke="#0d1117" stroke-width="1.5" opacity="0.95">'
            f'<title>[{d["ts"]}] {d["champ"]} killed by {d["killer"]} ({d["match_id"]}) @ ({d["x"]},{d["y"]})</title></circle>'
        )

    render_extra_layers(svg, extra, pt, SIZE, PAD)

    # Legend Footer
    ly = SIZE + 45
    svg.extend([
        f'<circle cx="{PAD + 10}" cy="{ly}" r="6" fill="#ffd33d"/><text x="{PAD + 22}" y="{ly + 4}" fill="#c9d1d9" font-size="12">Early &lt;10m ({early_cnt})</text>',
        f'<circle cx="{PAD + 175}" cy="{ly}" r="6" fill="#ff7b72"/><text x="{PAD + 187}" y="{ly + 4}" fill="#c9d1d9" font-size="12">Mid 10-20m ({mid_cnt})</text>',
        f'<circle cx="{PAD + 345}" cy="{ly}" r="6" fill="#d2a8ff"/><text x="{PAD + 357}" y="{ly + 4}" fill="#c9d1d9" font-size="12">Late &gt;20m ({late_cnt})</text>',
        f'<text x="{SIZE - PAD}" y="{ly + 4}" fill="#8b949e" font-size="11" text-anchor="end">Hover any dot in browser for timestamp &amp; killer</text>',
        '</svg>',
    ])

    safe_champ = args.champion.strip().replace(" ", "")
    out_file = save_report(BASE_DIR, f"heatmap_{role_filter}_{safe_champ}.svg", "\n".join(svg))
    print(f">>> Spatial death heatmap saved to: {out_file}")
    print(f"    Phase Breakdown: Early(<10m)={early_cnt} | Mid(10-20m)={mid_cnt} | Late(>20m)={late_cnt}")


if __name__ == "__main__":
    main()
