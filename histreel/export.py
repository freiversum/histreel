"""Schreibt SVG, HTML-Story und auf Wunsch PNG."""
import os
import shutil
import subprocess

from . import i18n, pages
from .i18n import tr

# Seite -> Dateiname auf Englisch (Deutsch: der Seitenname selbst)
SLIDES = {"cover": "cover", "zahlen": "numbers", "top": "top", "uhr": "week", "typ": "type", "ritual": "ritual",
          "jahrgang": "vintage", "archiv": "archive", "gedaechtnis": "memory",
          "vorjahr": "last-year", "rechner": "machines", "commits": "commits",
          "maschine": "system", "tipps": "tips", "bon": "receipt"}
CARD = {"de": "karte", "en": "card"}

HTML = """<!doctype html><html lang="__LANG__"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';script-src 'unsafe-inline'">
<title>Histreel __YEAR__</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{background:#2b281f;color:#f4efe2;font:16px/1.4 ui-monospace,monospace;min-height:100vh}
header{display:flex;justify-content:space-between;align-items:center;gap:16px;padding:16px 24px;flex-wrap:wrap}
button{font:inherit;background:none;color:inherit;border:2px solid #f4efe2;border-radius:99px;padding:8px 18px;cursor:pointer}
button[aria-pressed=true]{background:#f4efe2;color:#17150f}
nav{display:flex;gap:12px;flex-wrap:wrap}
main{display:flex;flex-direction:column;align-items:center;gap:16px;padding:0 24px 24px}
.s{display:none;height:calc(100vh - 170px);aspect-ratio:9/16;max-width:100%}
.s.on{display:block}.s svg{width:100%;height:100%;box-shadow:0 24px 60px #0008}
.dots{display:flex;gap:8px;flex-wrap:wrap;justify-content:center}.dots i{width:28px;height:6px;background:#f4efe233}
.dots i.on{background:#ffc421}
.all main{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:24px;align-items:start}
.all .s{display:block;height:auto;width:100%}.all .dots,.all .pn{display:none}
@media print{
*{-webkit-print-color-adjust:exact;print-color-adjust:exact}
@page{size:1080px 1920px;margin:0}body{background:none;min-height:0}header,.dots{display:none}
main,.all main{display:block;padding:0}
.s,.all .s{display:block;width:100%;height:100vh;margin:0 auto;break-after:page;break-inside:avoid}
.s:last-of-type{break-after:auto}.s svg{display:block;box-shadow:none}.s,.all .s{overflow:hidden}}
</style>
<header><b>HISTREEL __YEAR__</b><nav><button class="pn" id="prev">__BACK__</button><button class="pn" id="next">__NEXT__</button>
<button id="all" aria-pressed="false">__ALL__</button><button id="save">__SAVE__</button></nav></header>
<main>__SLIDES__<div class="dots">__DOTS__</div></main>
<script>
const $=id=>document.getElementById(id),s=[...document.querySelectorAll('.s')],m=[...document.querySelectorAll('.dots i')];
let i=0;
function go(k){i=(k+s.length)%s.length;s.forEach((e,j)=>e.classList.toggle('on',j==i));m.forEach((e,j)=>e.classList.toggle('on',j==i))}
$('prev').onclick=()=>go(i-1);$('next').onclick=()=>go(i+1);
$('all').onclick=()=>$('all').setAttribute('aria-pressed',document.body.classList.toggle('all'));
$('save').onclick=()=>{const u=URL.createObjectURL(new Blob([s[i].innerHTML],{type:'image/svg+xml'}));
Object.assign(document.createElement('a'),{href:u,download:'histreel-'+(i+1)+'.svg'}).click()};
addEventListener('keydown',e=>{if(e.key=='ArrowRight'||e.key==' '){e.preventDefault();go(i+1)}if(e.key=='ArrowLeft')go(i-1)});
s.forEach(e=>e.onclick=ev=>go(ev.offsetX<e.clientWidth/3?i-1:i+1));
go((+location.hash.slice(1)||1)-1);
</script></html>"""


def story(slides, year):
    page = HTML.replace("__LANG__", i18n.LANG).replace("__BACK__", tr("zurück")).replace("__NEXT__", tr("weiter"))
    page = page.replace("__ALL__", tr("alle Seiten")).replace("__SAVE__", tr("Seite als SVG")).replace("__YEAR__", str(year)).replace("__DOTS__", "<i></i>" * len(slides))
    return page.replace("__SLIDES__", "".join(f'<section class="s">{svg}</section>' for _, svg in slides))


def renderer():
    """Befehl, der aus SVG ein PNG macht, oder None."""
    if shutil.which("resvg"):
        return lambda src, dst: ["resvg", src, dst]
    if shutil.which("rsvg-convert"):
        return lambda src, dst: ["rsvg-convert", src, "-o", dst]
    return None


def _ours(filename):
    stem, ext = os.path.splitext(filename)
    if ext not in (".svg", ".png"):
        return False
    nr, _, name = stem.partition("-")
    return stem in CARD.values() or (len(nr) == 2 and nr.isdigit() and name in {*SLIDES, *SLIDES.values()})


def export(facts, outdir, host=None, png=False):
    """Schreibt alle Dateien und gibt ihre Pfade zurück."""
    os.makedirs(outdir, exist_ok=True)
    # Reste eines früheren Laufs könnten noch echte Namen zeigen
    for old in os.listdir(outdir):
        if _ours(old):
            os.remove(os.path.join(outdir, old))

    slides = pages.build(facts, host)
    english = i18n.LANG == "en"
    documents = [(f"{i:02d}-{SLIDES[name] if english else name}", svg) for i, (name, svg) in enumerate(slides, 1)]
    documents.append((CARD[i18n.LANG], pages.card(facts, host)))
    written = []

    def write(filename, content):
        path = os.path.join(outdir, filename)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        written.append(path)
        return path

    convert = renderer() if png else None
    for name, svg in documents:
        path = write(name + ".svg", svg)
        if convert:
            target = path[:-4] + ".png"
            subprocess.run(convert(path, target), check=True)
            written.append(target)
    write("story.html", story(slides, facts["year"]))
    return written
