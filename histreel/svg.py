"""Kleine SVG-Bausteine. Text wird als Pfade gesetzt, ohne Schriftdateien."""
import functools
import html
import json
from importlib import resources

PAPER, BAR, INK, RED, BLUE, YELLOW, GREY = (
    "#f4efe2", "#dbe8d2", "#17150f", "#e8421c", "#2036c8", "#ffc421", "#6d685a")


@functools.lru_cache(None)
def _faces():
    return json.loads(resources.files("histreel").joinpath("data/glyphs.json").read_text(encoding="utf-8"))


def _glyph(face, char):
    glyphs = _faces()[face]["glyphs"]
    return glyphs.get(char) or glyphs["?"]


def width(s, size, face="black", ls=0):
    upm = _faces()[face]["upm"]
    return sum(_glyph(face, c)[0] * size / upm + ls for c in s) - (ls if s else 0)


def text(x, y, s, size, fill=INK, face="black", anchor="start", ls=0, fit=None):
    s = str(s)
    if fit and width(s, size, face, ls) > fit:
        size *= fit / width(s, size, face, ls)
    w = width(s, size, face, ls)
    x -= {"start": 0, "middle": w / 2, "end": w}[anchor]
    scale = size / _faces()[face]["upm"]
    out = []
    for c in s:
        advance, path = _glyph(face, c)
        if path:
            out.append(f'<path transform="translate({x:.1f} {y}) scale({scale:.5f} {-scale:.5f})" d="{path}"/>')
        x += advance * scale + ls
    return f'<g fill="{fill}" aria-label="{html.escape(s)}">{"".join(out)}</g>'


def rect(x, y, w, h, fill, rx=0, extra=""):
    return f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{rx}" fill="{fill}" {extra}/>'


def paper(w, h, bg=PAPER, stripe=BAR, holes=True):
    """Endlospapier: Lesebalken und Lochrand."""
    o = [rect(0, 0, w, h, bg)]
    for y in range(120, h - 60, 160):
        o.append(rect(56, y, w - 112, 80, stripe))
    if holes:
        for x in (28, w - 28):
            o += [f'<circle cx="{x}" cy="{y}" r="11" fill="{INK}" opacity=".28"/>' for y in range(40, h, 80)]
            o.append(f'<path d="M{56 if x < 100 else w - 56} 0V{h}" stroke="{INK}" stroke-opacity=".25" '
                     f'stroke-width="2" stroke-dasharray="4 10"/>')
    return "".join(o)


def document(w, h, body, label):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'role="img" aria-label="{html.escape(label)}">{body}</svg>')
