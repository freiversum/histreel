"""Die Seiten des Rückblicks, gebaut nur aus den Fakten.

Jede Seitenfunktion gibt None zurück, wenn es für sie keinen Befund gibt.
"""
import datetime as dt
import math

from . import story
from .i18n import plural, tr, weekdays
from .story import MIN_CALLS, archetype, types, vintage  # noqa: F401  (auch für Tests und Aufrufer)
from .svg import BAR, BLUE, GREY, INK, PAPER, RED, YELLOW, document, paper, rect, text, width

L, R, W, H = 104, 976, 1080, 1920


def lines(y, rows, size, fill=INK, face="semi", lh=1.3):
    return "".join(text(L, y + i * size * lh, r, size, fill, face, fit=R - L) for i, r in enumerate(rows))


def heat(f, x, y, cw, ch, ink, gap=4):
    m = max(map(max, f["heat"])) or 1
    o = []
    for wd, row in enumerate(f["heat"]):
        for h, v in enumerate(row):
            op = 0.09 if not v else 0.3 + 0.7 * (v / m) ** 0.5
            o.append(rect(x + h * cw, y + wd * ch, cw - gap, ch - gap, ink, 3, f'fill-opacity="{op:.2f}"'))
    return "".join(o)


def reel(cx, cy, color, hole):
    """Filmspule."""
    o = f'<circle cx="{cx}" cy="{cy}" r="270" fill="{color}"/>'
    for i in range(6):
        w = math.radians(i * 60 - 90)
        o += f'<circle cx="{cx + 165 * math.cos(w):.1f}" cy="{cy + 165 * math.sin(w):.1f}" r="68" fill="{hole}"/>'
    return o + f'<circle cx="{cx}" cy="{cy}" r="58" fill="{hole}"/><circle cx="{cx}" cy="{cy}" r="22" fill="{color}"/>'


def p_cover(p, f, host):
    b = reel(540, 1330, RED, PAPER) + text(L, 420, "Hist", 300) + text(L, 690, "reel.", 300, RED)
    b += lines(820, p.text, 56)
    span = p.data["span"]
    b += text(540, 1700, f"{host}  ·  {span}" if host else span, 34, face="mono", anchor="middle")
    return {}, b


def p_numbers(p, f, host):
    b = text(L, 620, p.big, 420, BLUE, fit=R - L)
    b += text(L, 720, p.title[0], 72)
    b += lines(900, p.text, 52)
    for i, (label, n) in enumerate(p.rows):
        y = 1180 + i * 190
        b += rect(L, y, R - L, 4, INK) + text(L, y + 130, n, 120) + text(R, y + 118, label, 44, face="semi", anchor="end")
    return {}, b


def p_top(p, f, host):
    b = lines(300, p.title, 100, face="black")
    for i, (name, n) in enumerate(p.rows):
        y, color = 440 + i * 262, RED if i == 0 else INK
        b += text(L, y + 70, f"{i + 1}. {name}", 64, color, "monob", fit=620)
        b += text(R, y + 70, f"{n}×", 64, color, anchor="end")
        b += rect(L, y + 100, R - L, 70, "#ffffff", 4)
        b += rect(L, y + 100, round((R - L) * n / p.rows[0][1]), 70, color, 4)
    return {}, b


def p_week(p, f, host):
    b = lines(300, p.title, 72, YELLOW, "black")
    b += text(L, 580, p.big, 260, PAPER, fit=R - L)
    b += lines(690, p.text, 40, PAPER)
    b += heat(f, L + 60, 820, 33.8, 92, YELLOW)
    for i, name in enumerate(weekdays()):
        b += text(L, 820 + i * 92 + 56, name, 30, PAPER, "mono")
    for h in (0, 6, 12, 18):
        b += text(L + 60 + h * 33.8, 1510, h, 30, PAPER, "mono")
    b += lines(1620, p.more, 44, PAPER)
    return {"bg": "#14122b", "stripe": "#1c1a38", "ink": PAPER}, b


def p_type(p, f, host):
    title = p.data["lines"]
    b = lines(330, p.title, 80, INK, "black")
    b += text(L, 560, title[0], 170, fit=R - L) + text(L, 740, title[1], 170, fit=R - L)
    b += lines(880, p.text, 52)
    if p.rows:
        b += rect(L, 1130, R - L, 560, INK, 24)
        b += text(L + 48, 1230, p.more[0], 34, YELLOW, "mono")
        for i, (label, value) in enumerate(p.rows):
            y = 1360 + i * 130
            b += text(L + 48, y, value, 100, PAPER) + text(R - 48, y, label, 42, PAPER, "semi", "end")
    return {"bg": YELLOW, "stripe": "#f7b800"}, b


def p_ritual(p, f, host):
    b = lines(330, p.title, 100, PAPER, "black")
    b += text(L, 640, p.data["first"], 130, PAPER, "monob", fit=R - L)
    b += text(540, 820, "↓", 160, INK, anchor="middle")
    b += text(L, 1010, p.data["then"], 130, PAPER, "monob", fit=R - L)
    b += lines(1180, p.text, 52, PAPER)
    b += rect(L, 1380, R - L, 4, PAPER)
    b += text(L, 1500, p.big, 110, PAPER)
    b += lines(1590, p.more, 44, PAPER)
    return {"bg": RED, "stripe": "#dd3a15", "ink": PAPER}, b


def p_vintage(p, f, host):
    (_, classic), (_, modern) = p.rows
    b = lines(330, p.title, 90, INK, "black", 1.15)
    b += text(L, 800, p.big, 340, BLUE, fit=R - L)
    b += lines(930, p.text, 50)
    b += rect(L, 1120, R - L, 90, BLUE) + rect(L, 1120, (R - L) * p.data["share"] / 100, 90, INK)
    b += text(L, 1280, f"{p.rows[0][0]} {classic}", 36, INK, "mono")
    b += text(R, 1280, f"{p.rows[1][0]} {modern}", 36, BLUE, "mono", "end")
    if p.more:
        b += lines(1450, p.more, 50)
    b += text(L, 1720, p.data["formula"], 28, GREY, "mono", fit=R - L)
    return {}, b


def p_archive(p, f, host):
    b = lines(330, p.title, 100, PAPER, "black")
    b += text(L, 700, p.big, 340, YELLOW, fit=R - L)
    b += text(L, 850, p.data["name"], 110, PAPER, "monob", fit=R - L)
    b += lines(1010, p.text, 48, PAPER)
    if p.rows:
        b += rect(L, 1280, R - L, 4, PAPER)
        for i, (other, k) in enumerate(p.rows):
            y = 1370 + i * 90
            b += text(L, y, other, 52, PAPER, "mono", fit=600) + text(R, y, f"{k}×", 52, PAPER, "semi", "end")
    return {"bg": INK, "stripe": "#201d16", "ink": PAPER}, b


def p_memory(p, f, host):
    b = lines(330, p.title, 80, INK, "black", 1.2)
    b += text(L, 720, p.big, 240, RED, fit=R - L)
    d, i = dt.date(f["year"], 1, 1), 0
    while d.year == f["year"]:
        x, y = L + (i % 25) * 35, 850 + (i // 25) * 35
        used = d.isoformat() in f["per_day"]
        b += rect(x, y, 29, 29, RED if used else INK, 4, "" if used else 'fill-opacity=".12"')
        d, i = d + dt.timedelta(1), i + 1
    b += lines(1470, p.text, 46)
    if p.more:
        b += rect(L, 1570, R - L, 150, INK, 16)
        for k, row in enumerate(p.more):
            b += text(L + 36, 1635 + k * 55, row, 34, PAPER, "mono")
    return {}, b


def p_versus(p, f, host):
    b = lines(330, p.title, 100, face="black")
    b += text(L, 620, p.big, 300, BLUE, fit=R - L)
    b += lines(720, p.text, 52)
    before, now = str(p.data["year"]), str(f["year"])
    for x, color, label in ((L, GREY, before), (L + 200, INK, now),
                            (L + 400, RED, tr("{year}, mehr als {before}", year=now, before=before))):
        b += rect(x, 830, 40, 30, color) + text(x + 56, 856, label, 34, INK, "mono", fit=R - x - 56)
    top = max(max(a, c) for _, a, c in p.rows) or 1
    for i, (name, old, new) in enumerate(p.rows):
        y = 910 + i * 180
        b += text(L, y + 40, name, 48, INK, "monob", fit=600)
        b += text(R, y + 40, f"{old} → {new}", 44, anchor="end")
        b += rect(L, y + 64, (R - L) * old / top, 32, GREY, 3)
        b += rect(L, y + 104, (R - L) * new / top, 32, RED if new > old else INK, 3)
    for i, row in enumerate(p.more):
        b += text(L, 1680 + i * 46, row, 30, GREY, "mono", fit=R - L)
    return {}, b


def p_fleet(p, f, host):
    b = lines(330, p.title, 100, PAPER, "black")
    b += text(L, 600, p.big, 260, YELLOW)
    b += text(L + width(p.big, 260) + 48, 600, p.text[0], 70, PAPER, fit=R - L - width(p.big, 260) - 48)
    total = sum(n for _, n, _ in p.rows) or 1
    for i, (name, n, kind_name) in enumerate(p.rows):
        y = 680 + i * 210
        b += text(L, y + 50, name, 50, PAPER, "monob", fit=600) + text(R, y + 50, n, 50, PAPER, anchor="end")
        b += rect(L, y + 76, R - L, 50, "#3a372d", 4) + rect(L, y + 76, (R - L) * n / max(total, f["commands"]), 50, YELLOW, 4)
        b += text(L, y + 174, kind_name, 36, PAPER, "semi")
    b += lines(1525, p.more, 36, PAPER, "mono")
    b += rect(L, 1560, R - L, 4, PAPER)
    b += text(L, 1650, p.data["total"], 64, PAPER, fit=R - L)
    b += text(L, 1715, p.data["note"], 28, PAPER, "mono")
    return {"bg": INK, "stripe": "#201d16", "ink": PAPER}, b


def p_commits(p, f, host):
    b = lines(330, p.title, 100, PAPER, "black")
    b += text(L, 790, p.big, 380, YELLOW, fit=R - L)
    b += text(L, 915, p.text[0], 90, PAPER)
    b += text(L, 1005, p.text[1], 44, PAPER, "semi", fit=R - L)
    hand = p.data["hand"]
    for i in range(100 if p.rows else 0):    # ein Kästchen je Prozent, die von Hand in Rot
        b += rect(L + (i % 20) * 44, 1070 + (i // 20) * 62, 36, 52, RED if i >= 100 - hand else PAPER, 4)
    for i, (label, n) in enumerate(p.rows):
        y, color = 1475 + i * 115, RED if i else PAPER
        b += text(L, y, label, 40, color, "mono") + text(R, y, n, 72, color, anchor="end")
        if not i:
            b += rect(L, y + 35, R - L, 3, PAPER)
    b += lines(1690, p.more, 44, PAPER)
    return {"bg": INK, "stripe": "#201d16", "ink": PAPER}, b


def p_machine(p, f, host):
    b = lines(330, p.title, 100, INK, "black")
    b += text(L, 790, p.big, 380, BLUE, fit=R - L)
    b += text(L, 915, p.text[0], 90, fit=R - L)
    b += lines(1005, p.text[1:], 44)
    if p.rows:
        b += rect(L, 1130, R - L, 550, INK, 24)
        b += text(L + 48, 1208, "Flatpak", 34, YELLOW, "mono")
        for i, (label, n) in enumerate(p.rows):
            y = 1320 + i * 118
            b += text(L + 48, y, n, 96, PAPER) + text(R - 48, y, label, 42, PAPER, "semi", "end")
        b += text(L + 48, 1632, p.more[0], 32, PAPER, "mono", fit=R - L - 96)
    b += text(L, 1740, p.data["note"], 28, INK, "mono", fit=R - L)
    return {"bg": YELLOW, "stripe": "#f7b800"}, b


def p_tips(p, f, host):
    b = lines(330, p.title, 100, INK, "black")
    for i, (big, head, rows) in enumerate(p.rows):
        y = 560 + i * 390
        number = min(width(big, 130), 330)
        b += rect(L, y, R - L, 4, INK) + text(L, y + 140, big, 130, (RED, BLUE, INK)[i], fit=330)
        b += text(R, y + 128, head, 46, INK, "semi", "end", fit=R - L - number - 40)
        b += lines(y + 232, rows, 44)
    b += text(L, 1745, p.data["note"], 28, INK, "mono", fit=R - L)
    return {}, b


def p_receipt(p, f, host):
    x0, x1, top = 190, 890, 200
    b = (f'<path d="M{x0} {top}H{x1}V1720' + "".join(f"l-25 {-22 if i % 2 == 0 else 22}" for i in range(28))
         + 'Z" fill="#fffdf6"/>')
    b += text(540, 300, p.title[0], 76, anchor="middle")
    b += text(540, 352, f"{host} · {f['year']}" if host else str(f["year"]), 30, INK, "mono", "middle")

    def rule(y):
        return f'<path d="M{x0 + 40} {y}H{x1 - 40}" stroke="{INK}" stroke-width="3" stroke-dasharray="10 8"/>'

    def row(y, a, value, face="mono"):
        return text(x0 + 40, y, a, 34, INK, face, fit=450) + text(x1 - 40, y, value, 34, INK, face, "end")

    y, step = 420, 48 if p.data["extras"] else 54     # mit git und Journal wird es eng
    b += rule(y)
    for i, (name, n) in enumerate(p.rows):
        b += row(y + 66 + i * step, name, n)
    y += 66 + len(p.rows) * step
    b += rule(y - 20)
    for i, (a, value) in enumerate(p.more):
        b += row(y + 46 + i * step, a, value)
    y += 46 + len(p.more) * step
    b += rule(y - 20)
    b += row(y + 46, tr("SUMME"), tr("1 Jahr"), "monob")
    b += text(540, y + 130, p.text[0], 30, INK, "mono", "middle")
    bx = x0 + 90
    for i, digit in enumerate(f"{f['commands']}{f['characters']}{f['sudo']}{f['longest']}" * 3):
        w = 4 + int(digit) % 4 * 3
        if bx + w > x1 - 90:
            break
        b += rect(bx, y + 165, w, 60, INK)
        bx += w + 9 + i % 3 * 3
    return {"bg": INK, "stripe": "#201d16", "ink": PAPER}, b


LAYOUTS = {"cover": p_cover, "zahlen": p_numbers, "top": p_top, "uhr": p_week, "typ": p_type, "ritual": p_ritual,
           "jahrgang": p_vintage, "archiv": p_archive, "gedaechtnis": p_memory, "vorjahr": p_versus, "rechner": p_fleet,
           "commits": p_commits, "maschine": p_machine, "tipps": p_tips, "bon": p_receipt}


def frame(nr, total, year, kicker, body, bg=PAPER, stripe=BAR, ink=INK):
    o = paper(W, H, bg, stripe)
    o += text(L, 116, kicker, 30, ink, "monob", ls=3)
    o += text(R, 116, f"{nr:02d}/{total:02d}", 30, ink, "mono", "end")
    o += rect(L, 140, R - L, 6, ink)
    o += rect(L, 1780, R - L, 3, ink)
    o += text(L, 1840, f"HISTREEL {year}", 28, ink, "monob", ls=3)
    o += text(R, 1840, tr("lokal erzeugt"), 28, ink, "mono", "end")
    return document(W, H, o + body, kicker)


def build(f, host=None):
    """[(Name, SVG)] aller Seiten mit Befund."""
    found = story.build(f)
    out = []
    for i, page in enumerate(found, 1):
        colors, body = LAYOUTS[page.name](page, f, host)
        out.append((page.name, frame(i, len(found), f["year"], page.kicker, body, **colors)))
    return out


def card(f, host=None):
    """Teilkarte 1200×630."""
    o = paper(1200, 630, holes=False) + rect(0, 0, 1200, 14, INK)
    o += text(64, 120, "Histreel", 76) + text(64 + width("Histreel", 76), 120, ".", 76, RED)
    o += text(1136, 112, f"{host} · {f['year']}" if host else str(f["year"]), 28, INK, "mono", "end")
    o += text(58, 330, f["commands"], 210, BLUE, fit=470)
    o += text(64, 385, tr("Befehle an {days}", days=plural(f["days"], "Tag", "Tagen")), 34, face="semi")
    for i, (name, n) in enumerate(f["top"][:4]):
        y = 190 + i * 62
        o += text(560, y + 30, name, 28, INK, "monob", fit=320)
        o += rect(900, y + 4, round(170 * n / f["top"][0][1]), 34, RED if i == 0 else INK, 3)
        o += text(1136, y + 30, n, 28, INK, "semi", "end")
    o += rect(64, 438, 1072, 4, INK) + heat(f, 64, 462, 22, 15, INK, 3)
    if f["calls"] >= MIN_CALLS:
        o += text(1136, 506, tr("Typ: {type}", type="".join(types()[archetype(f)[0]][0])), 38, anchor="end", fit=540)
    o += text(1136, 559, tr("lokal erzeugt · nichts hochgeladen"), 22, GREY, "mono", "end")
    return document(1200, 630, o, tr("Histreel Teilkarte"))
