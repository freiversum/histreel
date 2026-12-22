#!/usr/bin/env python3
"""Erzeugt histreel/data/glyphs.json aus den Schriftdateien.

Nur beim Ändern der Schriften oder des Zeichenvorrats nötig; braucht fontTools.
"""
import json
import os

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

OUT = os.path.join(os.path.dirname(__file__), "..", "histreel", "data", "glyphs.json")
SANS = "/usr/share/fonts/Adwaita/AdwaitaSans-Regular.ttf"
MONO = "/usr/share/fonts/TTF/IBMPlexMono-{}.ttf"
CHARS = "".join(map(chr, [*range(32, 127), *range(160, 256)])) + "–—„“”‚‘’…→←↓×·•✓€"


def sans(weight):
    font = TTFont(SANS)
    axes = {"wght": weight}
    if "opsz" in {a.axisTag for a in font["fvar"].axes}:
        axes["opsz"] = 32
    return instantiateVariableFont(font, axes)


def extract(font):
    glyphs, cmap, hmtx = font.getGlyphSet(), font.getBestCmap(), font["hmtx"]
    out = {}
    for char in CHARS:
        name = cmap.get(ord(char))
        if name is None:
            continue
        pen = SVGPathPen(glyphs, ntos=lambda v: str(round(v)))
        glyphs[name].draw(pen)
        out[char] = [hmtx[name][0], pen.getCommands()]
    return {"upm": font["head"].unitsPerEm, "glyphs": out}


faces = {"black": sans(900), "semi": sans(600), "mono": TTFont(MONO.format("Regular")), "monob": TTFont(MONO.format("Bold"))}
with open(OUT, "w", encoding="utf-8") as fh:
    json.dump({k: extract(v) for k, v in faces.items()}, fh, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
print(f"{os.path.getsize(OUT) // 1024} KB")
