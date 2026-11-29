def _add_gold(svg, gold_list, pt, max_d):
    svg.append('<g id="layer-gold">')
    for g in gold_list:
        gx, gy = pt(g["x"], g["y"])
        r = round(3.5 + min(1.0, g["delta"] / max(max_d, 1)) * 8.5, 1)
        col = "#f2cc60" if g["combat"] else "#3fb950"
        tip = f'[{g["min"]}m] +{g["delta"]}g CS={g["cs"]} ({g["match_id"]})'
        svg.append(
            f'<circle cx="{gx}" cy="{gy}" r="{r}" fill="{col}" '
            f'fill-opacity="0.20" stroke="{col}" stroke-width="1"><title>{tip}</title></circle>'
        )
    svg.append("</g>")


def _add_ka(svg, ka_list, pt):
    svg.append('<g id="layer-kills">')
    for k in ka_list:
        kx, ky = pt(k["x"], k["y"])
        tip = f'[{k["ts"]}] {k["kind"]} {k["victim"]} ({k["match_id"]})'
        if k["kind"] == "KILL":
            svg.append(
                f'<g stroke="#56d364" stroke-width="2.2">'
                f'<line x1="{kx-5}" y1="{ky}" x2="{kx+5}" y2="{ky}"/>'
                f'<line x1="{kx}" y1="{ky-5}" x2="{kx}" y2="{ky+5}"/>'
                f'<title>{tip}</title></g>'
            )
        else:
            svg.append(
                f'<polygon points="{kx},{ky-4} {kx+4},{ky} {kx},{ky+4} {kx-4},{ky}" '
                f'fill="#79c0ff" stroke="#0d1117" stroke-width="1"><title>{tip}</title></polygon>'
            )
    svg.append("</g>")


def _add_wards(svg, wards, pt):
    svg.append('<g id="layer-wards" style="display:none;">')
    for w in wards:
        wx, wy = pt(w["x"], w["y"])
        tip = f'[{w["ts"]}] {w["wtype"]} ({w["match_id"]})'
        svg.append(
            f'<polygon points="{wx},{wy-4} {wx+4},{wy} {wx},{wy+4} {wx-4},{wy}" '
            f'fill="#e3b341" stroke="#0d1117" stroke-width="0.9"><title>{tip}</title></polygon>'
        )
    svg.append("</g>")


def render_extra_layers(svg: list, extra: dict, pt, size: int, pad: int) -> None:
    _add_gold(svg, extra["gold"], pt, max((g["delta"] for g in extra["gold"]), default=1))
    _add_ka(svg, extra["ka"], pt)
    _add_wards(svg, extra["wards"], pt)

    ly = size + 68
    sp_lbl = f"15m+ EnemyHalf {extra['enemy_half_mins']}/{extra['split_mins']}m"
    btns = [
        ("btn-kde", 0, 92, "KDE Grid", True),
        ("btn-wards", 100, 108, f"Wards ({len(extra['wards'])})", False),
        ("btn-gold", 216, 105, f"Gold ({len(extra['gold'])})", True),
        ("btn-ka", 329, 102, f"K+A ({len(extra['ka'])})", True),
    ]
    for bid, dx, w, lbl, act in btns:
        f, s, tc = ("#1f2937", "#58a6ff", "#c9d1d9") if act else ("#161b22", "#30363d", "#8b949e")
        svg.append(
            f'<g id="{bid}" style="cursor:pointer;">'
            f'<rect x="{pad+dx}" y="{ly-12}" width="{w}" height="19" rx="4" fill="{f}" stroke="{s}"/>'
            f'<text x="{pad+dx+w//2}" y="{ly+1}" fill="{tc}" font-size="11" text-anchor="middle">{lbl}</text></g>'
        )
    svg.append(f'<text x="{size - pad}" y="{ly+1}" fill="#9ca3af" font-size="11" text-anchor="end">{sp_lbl}</text>')
    js = (
        'window.addEventListener("DOMContentLoaded",function(){'
        '[["btn-kde","layer-kde"],["btn-wards","layer-wards"],["btn-gold","layer-gold"],["btn-ka","layer-kills"]]'
        '.forEach(function(p){var b=document.getElementById(p[0]),l=document.getElementById(p[1]);'
        'if(!b||!l)return;b.addEventListener("click",function(){'
        'var h=l.style.display==="none";l.style.display=h?"inline":"none";'
        'var r=b.querySelector("rect"),t=b.querySelector("text");'
        'if(r){r.setAttribute("fill",h?"#1f2937":"#161b22");r.setAttribute("stroke",h?"#58a6ff":"#30363d");}'
        'if(t)t.setAttribute("fill",h?"#c9d1d9":"#8b949e");});});});'
    )
    svg.append(f"<script><![CDATA[{js}]]></script>")