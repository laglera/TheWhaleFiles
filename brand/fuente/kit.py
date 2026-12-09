"""Kit de TheWhaleFiles: dirección B (carpeta-ballena), versión final."""
import math, pathlib
from outline import text_path

# Los másters se escriben en brand/, la carpeta padre de este script.
OUT = pathlib.Path(__file__).resolve().parents[1]
COBALT, DEEP, INK, WHITE = "#494fdf", "#2b2f9e", "#111318", "#ffffff"

# Perfil de la ballena: borde superior de la solapa delantera (de izquierda a derecha).
START = (24, 136)
CURVES = [
    ((24,114), (50,98), (88,96)),
    ((124,94), (148,108), (166,130)),
    ((172,120), (178,112), (184,106)),
    ((176,100), (170,92), (166,78)),
    ((178,84), (188,88), (194,96)),
    ((200,88), (210,84), (222,78)),
    ((218,96), (208,106), (196,112)),
    ((192,122), (194,132), (202,140)),
]
RIGHT_Y = 140

def bez(p0, c1, c2, p1, t):
    u = 1 - t
    return tuple(u**3*a + 3*u*u*t*b + 3*u*t*t*c + t**3*d for a, b, c, d in zip(p0, c1, c2, p1))

def sample():
    """Puntos del perfil, con la normal hacia la carpeta trasera en cada uno."""
    segs = []
    p0 = START
    for c1, c2, p1 in CURVES:
        pts = [bez(p0, c1, c2, p1, i / 40) for i in range(41)]
        segs.append(pts); p0 = p1
    segs.append([p0, (232, RIGHT_Y)])
    return segs

def offset_polyline(g):
    """Borde inferior de la carpeta trasera: el perfil desplazado g hacia arriba,
    con uniones redondas en las esquinas convexas y sin bucles en las cóncavas."""
    pts = []
    for seg in sample():
        for i, (x, y) in enumerate(seg):
            a = seg[max(i - 1, 0)]; b = seg[min(i + 1, len(seg) - 1)]
            dx, dy = b[0] - a[0], b[1] - a[1]
            n = math.hypot(dx, dy) or 1
            nx, ny = dy / n, -dx / n          # normal izquierda = hacia arriba
            q = (x + nx * g, y + ny * g)
            if pts and i == 0:
                # Unión redonda alrededor del vértice compartido.
                px, py = pts[-1]
                a0 = math.atan2(py - y, px - x); a1 = math.atan2(q[1] - y, q[0] - x)
                da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
                for k in range(1, 8):
                    ang = a0 + da * k / 8
                    pts.append((x + g * math.cos(ang), y + g * math.sin(ang)))
            pts.append(q)
    return remove_loops(pts)

def _cross(p, q, r, s):
    d = (q[0]-p[0])*(s[1]-r[1]) - (q[1]-p[1])*(s[0]-r[0])
    if abs(d) < 1e-9: return None
    t = ((r[0]-p[0])*(s[1]-r[1]) - (r[1]-p[1])*(s[0]-r[0])) / d
    u = ((r[0]-p[0])*(q[1]-p[1]) - (r[1]-p[1])*(q[0]-p[0])) / d
    if 0 < t < 1 and 0 < u < 1:
        return (p[0] + t*(q[0]-p[0]), p[1] + t*(q[1]-p[1]))
    return None

def remove_loops(pts):
    changed = True
    while changed:
        changed = False
        for i in range(len(pts) - 1):
            for j in range(len(pts) - 2, i + 1, -1):
                hit = _cross(pts[i], pts[i+1], pts[j], pts[j+1])
                if hit:
                    pts = pts[:i+1] + [hit] + pts[j+1:]
                    changed = True; break
            if changed: break
    return pts

def rdp(pts, eps=0.3):
    """Ramer-Douglas-Peucker: quita puntos que no cambian la forma más de eps."""
    if len(pts) < 3: return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    L = math.hypot(x2 - x1, y2 - y1) or 1
    dmax, idx = 0, 0
    for i in range(1, len(pts) - 1):
        x0, y0 = pts[i]
        d = abs((y2 - y1) * x0 - (x2 - x1) * y0 + x2 * y1 - y2 * x1) / L
        if d > dmax: dmax, idx = d, i
    if dmax <= eps: return [pts[0], pts[-1]]
    return rdp(pts[:idx + 1], eps)[:-1] + rdp(pts[idx:], eps)

def fmt(v): return f"{v:.1f}".rstrip("0").rstrip(".")

def back_path(g):
    edge = [p for p in offset_polyline(g) if 24 <= p[0] <= 232]
    edge[0] = (24, edge[0][1]); edge[-1] = (232, edge[-1][1])
    # El tramo final es horizontal hasta el borde: sin el punto suelto de antes.
    edge = rdp(edge)
    d = ("M24 64 A16 16 0 0 1 40 48 H92 A12 12 0 0 1 102 54 L110 66 H216 A16 16 0 0 1 232 82 "
         f"V{fmt(edge[-1][1])} ")
    d += " ".join(f"L{fmt(x)} {fmt(y)}" for x, y in reversed(edge[:-1])) + " Z"
    return d

def front_path(eye=True):
    d = f"M{START[0]} {START[1]} " + " ".join(
        f"C{c1[0]} {c1[1]} {c2[0]} {c2[1]} {p[0]} {p[1]}" for c1, c2, p in CURVES)
    d += f" H232 V208 A16 16 0 0 1 216 224 H40 A16 16 0 0 1 24 208 Z"
    if eye:  # ojo: hueco de verdad, no un círculo blanco pintado encima
        d += " M49 128 A7 7 0 1 0 63 128 A7 7 0 1 0 49 128 Z"
    return d

def symbol_body(back=DEEP, front=COBALT, eye=True, g=6):
    return (f'<path fill="{back}" d="{back_path(g)}"/>'
            f'<path fill="{front}" fill-rule="evenodd" d="{front_path(eye)}"/>')

def svg(body, w=256, h=256, title="TheWhaleFiles"):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:g}" width="{w:g}" height="{h:g}" '
            f'role="img" aria-labelledby="t"><title id="t">{title}</title>{body}</svg>\n')

TAIL = "M-5 0 V-8 C-13 -10 -21 -16 -25 -27 C-16 -25 -8 -22 0 -15 C8 -22 16 -25 25 -27 C21 -16 13 -10 5 -8 V0 Z"

def wordmark(x, baseline, size, ink=INK, accent=COBALT, weight=780, tracking=-0.035):
    d, width, pos = text_path("thewhalefıles", x, baseline, size, weight, tracking)
    ix, adv = pos[9]; s = size / 100
    tail = (f'<path fill="{accent}" transform="translate({ix + adv/2:.1f} {baseline - 0.60*size:.1f}) '
            f'scale({s*1.35:.3f})" d="{TAIL}"/>')
    return f'<g id="wordmark"><path fill="{ink}" d="{d}"/>{tail}</g>', width

def write(name, content):
    (OUT / name).write_text(content); return OUT / name

# --- Símbolo -----------------------------------------------------------------
write("twf-symbol.svg", svg(f'<g id="symbol">{symbol_body()}</g>', title="TheWhaleFiles · símbolo"))
# Versión pequeña (≤ 32 px): sin ojo y con canal más ancho.
write("twf-symbol-small.svg", svg(f'<g id="symbol">{symbol_body(eye=False, g=12)}</g>',
                                   title="TheWhaleFiles · símbolo pequeño"))
# Sobre fondo oscuro: la carpeta trasera aclara para no fundirse con el negro.
write("twf-symbol-on-dark.svg", svg(f'<g id="symbol">{symbol_body(back="#9a9ef5", front=COBALT)}</g>'))

# --- Composiciones ------------------------------------------------------------
SIZE = 112
wm, wm_w = wordmark(0, 0, SIZE)

def horizontal(ink=INK, accent=COBALT, back=DEEP, front=COBALT):
    # Símbolo de 256 de alto; el logotipo con su altura x centrada en la carpeta.
    w, width = wordmark(280, 172, SIZE, ink, accent)
    return svg(f'<g id="symbol">{symbol_body(back, front)}</g>{w}', w=round(280 + width + 16), h=256,
               title="TheWhaleFiles")

def stacked(ink=INK, accent=COBALT, back=DEEP, front=COBALT):
    w, width = wordmark(0, 0, SIZE, ink, accent)
    W = max(width, 256) + 32
    sx = (W - 256) / 2; wx = (W - width) / 2
    w, _ = wordmark(wx, 256 + 24 + 92, SIZE, ink, accent)
    return svg(f'<g id="symbol" transform="translate({sx:.1f} 0)">{symbol_body(back, front)}</g>{w}',
               w=round(W), h=400, title="TheWhaleFiles")

def wordmark_only(ink=INK, accent=COBALT):
    w, width = wordmark(16, 120, SIZE, ink, accent)
    return svg(w, w=round(width + 32), h=160, title="TheWhaleFiles")

write("twf-horizontal.svg", horizontal())
write("twf-horizontal-on-dark.svg", horizontal(ink=WHITE, accent="#9a9ef5", back="#9a9ef5"))
write("twf-stacked.svg", stacked())
write("twf-stacked-on-dark.svg", stacked(ink=WHITE, accent="#9a9ef5", back="#9a9ef5"))
write("twf-wordmark.svg", wordmark_only())
write("twf-wordmark-on-dark.svg", wordmark_only(ink=WHITE, accent="#9a9ef5"))
print("kit ok")
