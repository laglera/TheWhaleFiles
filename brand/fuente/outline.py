"""Texto de Inter Tight → trazos SVG (sin depender de fuentes instaladas)."""
import functools
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.varLib import instancer

FONT = str(__import__("pathlib").Path(__file__).resolve().parents[2] / "app/static/fonts/inter-tight-latin.woff2")

@functools.lru_cache(None)
def font(weight):
    f = TTFont(FONT)
    if "fvar" in f:
        f = instancer.instantiateVariableFont(f, {"wght": weight})
    return f

def text_path(text, x, baseline, size, weight=700, tracking=0.0, skip=()):
    """Devuelve (d, ancho, posiciones). `skip`: índices de letras que no se dibujan
    (se sustituyen por glifos propios), pero sí ocupan su sitio."""
    f = font(weight)
    upm = f["head"].unitsPerEm
    scale = size / upm
    cmap = f.getBestCmap(); gs = f.getGlyphSet(); hmtx = f["hmtx"]
    pen = SVGPathPen(gs)
    cursor = x; positions = []
    for i, ch in enumerate(text):
        name = cmap[ord(ch)]
        adv = hmtx[name][0] * scale
        positions.append((cursor, adv))
        if i not in skip:
            gs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, cursor, baseline)))
        cursor += adv + tracking * size
    return pen.getCommands(), cursor - x - tracking * size, positions

if __name__ == "__main__":
    f = TTFont(FONT); print("fvar" in f, [a.axisTag + str((a.minValue, a.maxValue)) for a in f["fvar"].axes] if "fvar" in f else "")
    d, w, _ = text_path("whalefiles", 0, 100, 100, 800)
    print(len(d), round(w))
