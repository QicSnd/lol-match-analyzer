def _add_gold(svg, gold_list, pt, max_d):
    svg.append('<g id="layer-gold">')
    for g in gold_list:
        gx, gy = pt(g["x"], g["y"])
        r = round(3.5 + min(1.0, g["delta"] / max(max_d, 1)) * 9.0, 1)
        col = "#f2cc60" if g["combat"] else "#3fb950"
        tip = f'[{g["min"]}m] +{g["delta"]}g CS={g["cs"]} ({g["match_id"]})'
        svg.append(f'<circle cx="{gx}" cy="{gy}" r="{r}" fill="{col}" fill-opacity="0.22" stroke="{col}" stroke-width="1"><title>{tip}</title></circle>')
    svg.append("</g>")

def _add_ka(svg, ka_list, pt):
    svg.append('<g id="layer-kills">')
    for k in ka_list:
        kx, ky = pt(k["x"], k["y"])
        tip = f'[{k["ts"]}] {k["kind"]} {k["victim"]} ({k["match_id"]})'
        if k["kind"] == "KILL":
            svg.append(f'<g stroke="#56d364" stroke-width="2.2"><line x1="{kx-5}" y1="{ky}" x2="{kx+5}" y2="{ky}"/><line x1="{kx}" y1="{ky-5}" x2="{kx}" y2="{ky+5}"/><title>{tip}</title></g>')
        else:
            svg.append(f'<polygon points="{kx},{ky-4} {kx+4},{ky} {kx},{ky+4} {kx-4},{ky}" fill="#79c0ff" stroke="#0d1117" stroke-width="1"><title>{tip}</title></polygon>')
    svg.append("</g>")

def _add_split(svg, trails, pt):
    cols = ["#38bdf8", "#a78bfa", "#34d399", "#fbbf24"]
    svg.append('<g id="layer-split" style="display:none;">')
    for i, tr in enumerate(trails):
        c = cols[i % len(cols)]
        pts = " ".join(f"{pt(s['x'], s['y'])[0]},{pt(s['x'], s['y'])[1]}" for s in tr)
        if len(tr) >= 2:
            svg.append(f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="1.8" stroke-dasharray="4,3" opacity="0.8"/>')
        for s in tr:
            sx, sy = pt(s["x"], s["y"])
            svg.append(f'<circle cx="{sx}" cy="{sy}" r="3" fill="{c}"><title>[{s["min"]}m+] Split ({s["match_id"]})</title></circle>')
    svg.append("</g>")

def _add_wards(svg, wards, pt):
    svg.append('<g id="layer-wards" style="display:none;">')
    for w in wards:
        wx, wy = pt(w["x"], w["y"])
        svg.append(f'<polygon points="{wx},{wy-4} {wx+4},{wy} {wx},{wy+4} {wx-4},{wy}" fill="#e3b341" stroke="#0d1117" stroke-width="0.9"><title>[{w["ts"]}] {w["wtype"]} ({w["match_id"]})</title></polygon>')
    svg.append("</g>")

def render_extra_layers(svg: list, extra: dict, pt, size: int, pad: int) -> None:
    _add_gold(svg, extra["gold"], pt, max((g["delta"] for g in extra["gold"]), default=1))
    _add_ka(svg, extra["ka"], pt)
    _add_split(svg, extra["trails"], pt)
    _add_wards(svg, extra["wards"], pt)
    ly, sp_cnt = size + 68, sum(len(t) for t in extra["trails"])
    btns = [("btn-split",0,150,f"15m+ Split ({sp_cnt})",False),("btn-wards",158,120,f"Wards ({len(extra['wards'])})",False),("btn-gold",286,110,f"Gold ({len(extra['gold'])})",True),("btn-ka",404,110,f"K+A ({len(extra['ka'])})",True)]
    for bid, dx, w, lbl, act in btns:
        f, s, tc = ("#1f2937","#58a6ff","#c9d1d9") if act else ("#161b22","#30363d","#8b949e")
        svg.append(f'<g id="{bid}" style="cursor:pointer;"><rect x="{pad+dx}" y="{ly-12}" width="{w}" height="19" rx="4" fill="{f}" stroke="{s}"/><text x="{pad+dx+w//2}" y="{ly+1}" fill="{tc}" font-size="11" text-anchor="middle">{lbl}</text></g>')
    js = 'window.addEventListener("DOMContentLoaded",function(){[["btn-split","layer-split"],["btn-wards","layer-wards"],["btn-gold","layer-gold"],["btn-ka","layer-kills"]].forEach(function(p){var b=document.getElementById(p[0]),l=document.getElementById(p[1]);if(!b||!l)return;b.addEventListener("click",function(){var h=l.style.display==="none";l.style.display=h?"inline":"none";var r=b.querySelector("rect"),t=b.querySelector("text");if(r){r.setAttribute("fill",h?"#1f2937":"#161b22");r.setAttribute("stroke",h?"#58a6ff":"#30363d");}if(t)t.setAttribute("fill",h?"#c9d1d9":"#8b949e");});});});'
    svg.append(f'<script><![CDATA[{js}]]></script>')
