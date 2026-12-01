"""Extruded pixel-block SVG generator in the text-to-cad 'relief' style."""
S, D = 0.5, 0.84  # cell size, extrusion depth (projected up-right)

PAL = {
 "blue":  dict(front=("#39b0e9","#249ddd","#1785bf"), top=("#94d9fa","#51ade1"), side=("#258cc5","#0b5887"), line="#123e59", hi="#d1f1ff"),
 "lblue": dict(front=("#b9e6fb","#9bd6f4","#7cc3ea"), top=("#dff4fe","#b6e3f8"), side=("#5fa9d3","#2f7fae"), line="#123e59", hi="#ffffff"),
 "green": dict(front=("#3fcf86","#21b46b","#16925a"), top=("#a6efc7","#5fd296"), side=("#1f9a5c","#0b6038"), line="#0f3b27", hi="#d6ffe9"),
 "lgreen":dict(front=("#c2f2d6","#a2e6be","#82d6a5"), top=("#e6fbef","#bdeed1"), side=("#5cbf8a","#2d8a5a"), line="#0f3b27", hi="#ffffff"),
 "amber": dict(front=("#ffc56b","#ffb347","#f0952a"), top=("#ffe6b8","#ffcc80"), side=("#e08a1e","#a85a08"), line="#4a2a08", hi="#fff3dc"),
}

def cells(rows):
    return {(i, j) for j, r in enumerate(rows) for i, c in enumerate(r) if c == "#"}

def loops(cs):
    E = {}
    for i, j in cs:
        if (i, j-1) not in cs: E[(i, j)] = (i+1, j)
        if (i+1, j) not in cs: E[(i+1, j)] = (i+1, j+1)
        if (i, j+1) not in cs: E[(i+1, j+1)] = (i, j+1)
        if (i-1, j) not in cs: E[(i, j+1)] = (i, j)
    out = []
    while E:
        a = next(iter(E)); ring = [a]; p = E.pop(a)
        while p != a:
            ring.append(p); p = E.pop(p)
        k = [q for n, q in enumerate(ring) if not (
            (ring[n-1][0] == q[0] == ring[(n+1) % len(ring)][0]) or (ring[n-1][1] == q[1] == ring[(n+1) % len(ring)][1]))]
        out.append(k)
    return out

f = lambda v: f"{v:.3f}".rstrip("0").rstrip(".")
def P(pts): return "M" + "L".join(f"{f(x)},{f(y)}" for x, y in pts) + "Z"

def runs(keys):
    keys = sorted(keys); res = []
    for k in keys:
        if res and res[-1][0] == k[0] and res[-1][2] == k[1]: res[-1][2] = k[1] + 1
        else: res.append([k[0], k[1], k[1] + 1])
    return res

_uid = [0]
def block(rows, pal, ox=0, oy=0, scale=1.0):
    """Return (defs, body) for one extruded bitmap at offset (units)."""
    _uid[0] += 1; u = f"r{_uid[0]}"; c = PAL[pal]; s = S * scale; d = D * scale
    cs = cells(rows); w = max(i for i, _ in cs) + 1; h = max(j for _, j in cs) + 1
    W, H = w * s, h * s
    defs = (f'<linearGradient id="{u}f" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{f(W*.6)}" y2="{f(H)}"><stop stop-color="{c["front"][0]}"/><stop offset=".5" stop-color="{c["front"][1]}"/><stop offset="1" stop-color="{c["front"][2]}"/></linearGradient>'
            f'<linearGradient id="{u}t" gradientUnits="userSpaceOnUse" x1="0" y1="{f(-d)}" x2="{f(W)}" y2="{f(H)}"><stop stop-color="{c["top"][0]}"/><stop offset="1" stop-color="{c["top"][1]}"/></linearGradient>'
            f'<linearGradient id="{u}s" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{f(W+d)}" y2="{f(H*.75)}"><stop stop-color="{c["side"][0]}"/><stop offset="1" stop-color="{c["side"][1]}"/></linearGradient>')
    sw = f(0.038 * scale)
    quads = []
    for j, a, b in runs([(j, i) for i, j in cs if (i, j-1) not in cs]):  # top faces
        y = j*s; x0, x1 = a*s, b*s
        quads.append((x0 - y, f"url(#{u}t)", [(x0, y), (x1, y), (x1+d, y-d), (x0+d, y-d)]))
    for i, a, b in runs([(i+1, j) for i, j in cs if (i+1, j) not in cs]):  # right faces
        x = i*s; y0, y1 = a*s, b*s
        quads.append((x - y1, f"url(#{u}s)", [(x, y0), (x+d, y0-d), (x+d, y1-d), (x, y1)]))
    quads.sort(key=lambda q: -q[0])
    body = "".join(f'<path d="{P(p)}" fill="{fill}" stroke="{c["line"]}" stroke-width="{sw}" stroke-linejoin="round"/>' for _, fill, p in quads)
    front = "".join(P([(x*s, y*s) for x, y in r]) for r in loops(cs))
    body += (f'<clipPath id="{u}c"><path d="{front}" clip-rule="evenodd"/></clipPath>'
             f'<path d="{front}" fill="url(#{u}f)" fill-rule="evenodd" stroke="{c["line"]}" stroke-width="{sw}" stroke-linejoin="round"/>'
             f'<g clip-path="url(#{u}c)"><path d="{front}" fill="none" stroke="{c["hi"]}" stroke-opacity=".45" stroke-width="{f(.037*scale)}" transform="translate({f(.042*scale)} {f(.042*scale)})"/></g>')
    return defs, f'<g transform="translate({f(ox)} {f(oy)})">{body}</g>', (W + d, H, d)

def svg(parts, pad=0.4, label="cad-to-bom"):
    """parts: list of (rows, pal, ox, oy[, scale]). Returns svg string sized to content."""
    defs, bodies, maxx, maxy, miny = "", "", 0, 0, 0
    for p in parts:
        rows, pal, ox, oy = p[:4]; sc = p[4] if len(p) > 4 else 1
        dd, b, (w, h, d) = block(rows, pal, ox, oy, sc)
        defs += dd; bodies += b
        maxx = max(maxx, ox + w); maxy = max(maxy, oy + h); miny = min(miny, oy - d)
    x0, y0 = -pad, miny - pad; W, H = maxx + 2*pad, maxy - miny + 2*pad
    sh = (f'<filter id="sh" x="-30%" y="-40%" width="170%" height="200%" color-interpolation-filters="sRGB"><feGaussianBlur in="SourceAlpha" stdDeviation=".075"/>'
          f'<feOffset dx=".035" dy=".10" result="o"/><feFlood flood-color="#06281a" flood-opacity=".22"/><feComposite in2="o" operator="in"/></filter>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{f(x0)} {f(y0)} {f(W)} {f(H)}" role="img" aria-label="{label}"><title>{label}</title>'
            f'<defs>{sh}{defs}</defs><use href="#art" filter="url(#sh)"/><g id="art">{bodies}</g></svg>')

G = {
 "C": ["######","######","######","###...","###...","######","######","######"],
 "A": ["######","######","##..##","##..##","######","######","##..##","##..##"],
 "D": ["#####.","######","##..##","##..##","##..##","##..##","######","#####."],
 "T": ["######","######","######","..##..","..##..","..##..","..##..","..##.."],
 "O": ["######","######","##..##","##..##","##..##","##..##","######","######"],
 "B": ["#####.","######","##..##","#####.","######","##..##","######","#####."],
 "M": ["########","########","##.##.##","##.##.##","##.##.##","##.##.##","##.##.##","##.##.##"],
 "-": ["....","....","....","####","####","....","....","...."],
}
def word(text, pals, ox=0, oy=0, gap=0.42, scale=1.0):
    parts, x = [], ox
    for ch, pal in zip(text, pals):
        parts.append((G[ch], pal, x, oy, scale)); x += (len(G[ch][0]) * S + D + gap) * scale
    return parts, x
