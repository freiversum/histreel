"""Die Story-Seiten der TUI als Blatt Endlospapier in Zellen.

`draw()` ist eine reine Funktion: Seite und Größe hinein, Zellen heraus. Texte
kommen aus story.py, Farben vom SVG-Export. Was nicht in den Satzspiegel passt
oder auf anderem Inhalt landet, steht in `Sheet.problems`, damit die Tests es
finden.
"""
import datetime as dt
import math
import random

from . import blockfont, story
from .i18n import tr, weekdays
from .svg import BAR, BLUE, GREY, INK, PAPER, RED, YELLOW

GREEN = "#1f7a3d"
NIGHT = "#14122b"
THEMES = {  # Hintergrund, Streifen, Schrift, Nebentext
    "paper": (PAPER, BAR, INK, GREY),
    "night": (NIGHT, "#1c1a38", PAPER, "#9a96b8"),
    "yellow": (YELLOW, "#f7b800", INK, "#5c4700"),
    "red": (RED, "#dd3a15", PAPER, "#ffd9cf"),
    "ink": (INK, "#201d16", PAPER, "#9a9484"),
}
PAGE_THEMES = {"uhr": "night", "typ": "yellow", "ritual": "red", "archiv": "ink", "rechner": "ink", "bon": "ink",
               "commits": "ink", "maschine": "yellow"}
WHITE = "#fffdf6"


def mix(color, ground, share):
    """share von color über ground."""
    a, b = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (color, ground))
    return "#" + "".join(f"{round(x * share + y * (1 - share)):02x}" for x, y in zip(a, b))


def clip(word, room):
    word = str(word)
    return word if len(word) <= room else word[:max(0, room - 1)] + "…"


def wrap(rows, room):
    """Zeilen zu möglichst wenigen zusammenziehen, die in room passen."""
    out = []
    for word in " ".join(rows).split():
        if out and len(out[-1]) + 1 + len(word) <= room:
            out[-1] += " " + word
        else:
            out.append(word)
    return out


class Sheet:
    def __init__(self, w, h, theme, number, total, kicker, year):
        self.w, self.h = w, h
        self.bg, self.stripe, self.ink, self.dim = THEMES[theme]
        self.roomy = w >= 100 and h >= 28
        self.left = 9 if self.roomy else 6
        self.room = w - 2 * self.left
        self.cells = [[(" ", self.ink, self.stripe if (y // 2) % 2 and self.left - 4 <= x < w - self.left + 4
                        else self.bg, False) for x in range(w)] for y in range(h)]
        self.taken, self.problems, self.strings = set(), [], []
        hole = mix(self.ink, self.bg, 0.3)
        for y in range(1, h, 2):
            for x in (1, w - 2):
                if 0 <= x < w:
                    self.cells[y][x] = ("●", hole, self.bg, False)
        # Kopf und Fuß; dazwischen liegt der Satzspiegel [top, bottom)
        head = 1
        page = f"{number:02d}/{total:02d}"
        self.put(self.left, head, clip(kicker, self.room - len(page) - 2), bold=True)
        self.put(w - self.left - len(page), head, page)
        # klein: keine Linie, dafür oben derselbe Leerraum wie unten
        self.top, self.bottom = 3, h - 1
        if self.roomy:
            self.put(self.left, head + 1, "━" * self.room)
            self.top = head + 3
            self.put(self.left, h - 3, "─" * self.room)
            self.put(self.left, h - 2, f"HISTREEL {year}", bold=True)
            self.bottom = h - 4

    # ---- Zeichnen ----

    def _set(self, x, y, ch, fg, bg, bold, what):
        if not (self.left <= x < self.w - self.left and 0 <= y < self.h):
            self.problems.append(("außerhalb", what, x, y))
        elif (x, y) in self.taken:
            self.problems.append(("überlappt", what, x, y))
        if 0 <= x < self.w and 0 <= y < self.h:
            self.cells[y][x] = (ch, fg or self.ink, bg or self.cells[y][x][2], bold)

    def put(self, x, y, text, fg=None, bold=False, bg=None):
        text = str(text)
        self.strings.append(text)
        for i, ch in enumerate(text):
            self._set(x + i, y, ch, fg, bg, bold, text)
            if ch != " ":
                self.taken.add((x + i, y))

    def fill(self, x, y, w, h, color):
        """Fläche; Text darf darauf, anderer Inhalt darunter nicht."""
        for row in range(y, y + h):
            for col in range(x, x + w):
                self._set(col, row, " ", None, color, False, "Fläche")

    def bar(self, x, y, length, color, rows=1, track=None, whole=0):
        for r in range(rows):
            self.put(x, y + r, "█" * length, color)
            if track and whole > length:
                self.put(x + length, y + r, "█" * (whole - length), track)

    def center(self, y, text, fg=None, bold=False):
        self.put((self.w - len(text)) // 2, y, text, fg, bold)

    def lines(self, y, rows, fg=None, bold=False, x=None):
        for i, row in enumerate(rows):
            self.put(self.left if x is None else x, y + i, row, fg, bold)
        return len(rows)

    # ---- Große Schrift ----

    def scale(self, words, rows, room=None):
        """Größte Stufe, in der alle Wörter in room × rows passen; None, wenn keine."""
        room = room or self.room
        if not all(blockfont.known(word) for word in words):
            return None
        for kx, ky in ((3, 4), (2, 4), (2, 3), (2, 2), (1, 2), (1, 1)):
            gaps = len(words) - 1
            if (max(blockfont.width(word, kx) for word in words) <= room
                    and len(words) * blockfont.height(ky) + gaps <= rows):
                return kx, ky
        return None

    def big(self, words, color, rows, x=None, room=None):
        """(Höhe, Zeichner) für Wörter untereinander, als Blockschrift oder notfalls fett."""
        x = self.left if x is None else x
        room = room or self.w - self.left - x
        size = self.scale(words, rows, room)
        if size is None:
            return len(words), lambda y: self.lines(y, [clip(word, room) for word in words], color, True, x)
        kx, ky = size
        step = blockfont.height(ky) + 1

        def paint(y):
            for i, word in enumerate(words):
                self.strings.append(word)
                for col, row, ch in blockfont.cells(word, kx, ky):
                    self._set(x + col, y + i * step + row, ch, color, None, False, word)
                    self.taken.add((x + col, y + i * step + row))

        return len(words) * step - 1, paint

    # ---- Satz ----

    def flow(self, blocks):
        """Blöcke [(Höhe, Zeichner)] in den Satzspiegel setzen, Restzeilen gleichmäßig verteilen."""
        blocks = [b for b in blocks if b and b[0]]
        room = self.bottom - self.top
        free = room - sum(height for height, _ in blocks)
        if free < 0:
            self.problems.append(("zu hoch", self.strings[0], -free, room))
        gaps = len(blocks) - 1
        if 0 <= free < gaps:
            self.problems.append(("eng", self.strings[0], gaps - free, room))
        gap = max(0, min(3 if self.roomy else 1, free // gaps)) if gaps else 0
        rest = max(0, free - gap * gaps)
        y = self.top + min(2, rest // 2)        # alle Abstände gleich, der Rest bleibt unten
        for height, paint in blocks:
            paint(y)
            y += height + gap

    def spare(self, *others):
        """Zeilen, die neben den anderen Blöcken samt Abständen für die große Schrift bleiben."""
        others = [b for b in others if b and b[0]]
        return self.bottom - self.top - sum(h for h, _ in others) - len(others)

    def beside(self, word, color, rows, texts):
        """Große Schrift links, Texte [(Zeilen, Farbe, fett)] rechts daneben: spart Zeilen."""
        size = self.scale([word], rows, self.room * 3 // 5)
        kx, ky = size or (1, 1)
        x = self.left + blockfont.width(word, kx) + 3
        side = [(row, fg, bold) for block, fg, bold in texts for row in wrap(block, self.w - self.left - x)]
        height, paint = self.big([word], color, rows, room=self.room * 3 // 5)

        def both(y):
            paint(y)
            top = y + max(0, (height - len(side)) // 2)
            for i, (row, fg, bold) in enumerate(side):
                self.put(x, top + i, row, fg, bold)

        return max(height, len(side)), both

    def text(self, rows, fg=None, bold=False):
        rows = wrap(rows, self.room) if rows else []
        return len(rows), lambda y: self.lines(y, rows, fg, bold)


def one(paint):
    return 1, paint


def stack(blocks):
    """Mehrere Blöcke ohne Abstand als einer."""
    def paint(y):
        for height, each in blocks:
            each(y)
            y += height

    return sum(height for height, _ in blocks), paint


# ---- Seiten ----------------------------------------------------------------

def reel(s, cx, cy, r):
    """Filmspule wie auf dem Titelblatt des Exports."""
    holes = [(math.cos(a) * r * 1.22, math.sin(a) * r * 1.22) for a in (i * math.pi / 3 for i in range(6))]

    def red(x, y):
        d = math.hypot(x, y)
        return r * .16 < d <= 2 * r and not any(math.hypot(x - hx, y - hy) < r * .46 for hx, hy in holes)

    for row in range(-r, r + 1):
        for col in range(-2 * r, 2 * r + 1):
            top, low = red(col, row * 2 - .5), red(col, row * 2 + .5)
            if top or low:
                s._set(cx + col, cy + row, "█" if top and low else "▀" if top else "▄", RED, None, False, "Spule")
                s.taken.add((cx + col, cy + row))


def p_cover(s, p, f):
    room = s.bottom - s.top
    height, paint = s.big(["Hist", "reel."], None, room - 4)
    size = s.scale(["Hist", "reel."], room - 4)

    def title(y):
        if size is None:
            paint(y)
            return
        kx, ky = size
        for i, (word, color) in enumerate((("Hist", s.ink), ("reel.", RED))):
            s.big([word], color, blockfont.height(ky))[1](y + i * (blockfont.height(ky) + 1))
        used = blockfont.width("reel.", kx)
        free = s.room - used - 4
        r = min((height - 1) // 2, (free - 1) // 4)
        if r >= 4:
            reel(s, s.w - s.left - 2 * r - 1, y + height // 2, r)

    s.flow([(height, title), s.text(p.text, bold=True), one(lambda y: s.put(s.left, y, p.data["span"], s.dim))])


def p_numbers(s, p, f):
    rules = s.roomy
    step = 2 if rules else 1

    def stats(y):
        for i, (label, n) in enumerate(p.rows):
            if rules:
                s.put(s.left, y + i * step, "─" * s.room, mix(s.ink, s.bg, 0.45))
            row = y + i * step + (step - 1)
            s.put(s.left, row, n, BLUE, True)
            s.put(s.w - s.left - len(label), row, label)

    title, said, table = s.text(p.title, bold=True), s.text(p.text, s.dim), (step * len(p.rows), stats)
    s.flow([s.big([p.big], BLUE, s.spare(title, said, table)), title, said, table])


def p_top(s, p, f):
    peak = p.rows[0][1] or 1
    thick = 2 if s.bottom - s.top >= 22 else 1

    def entry(i, name, n):
        color = RED if i == 0 else s.ink

        def paint(y):
            count = f"{n}×"
            s.put(s.left, y, clip(f"{i + 1}. {name}", s.room - len(count) - 2), color, True)
            s.put(s.w - s.left - len(count), y, count, color, True)
            s.bar(s.left, y + 1, max(1, round(s.room * n / peak)), color, thick, mix(s.ink, s.bg, 0.1), s.room)

        return 1 + thick, paint

    s.flow([s.text(p.title, bold=True), *[entry(i, name, n) for i, (name, n) in enumerate(p.rows)]])


def p_week(s, p, f):
    wide = max(2, min(4, (s.room - 4) // 24))
    peak = max(map(max, f["heat"])) or 1
    x = s.left + 4

    def grid(y):
        for i, (name, row) in enumerate(zip(weekdays(), f["heat"])):
            s.put(s.left, y + i, name, s.dim)
            for hour, v in enumerate(row):
                share = 0.1 if not v else 0.3 + 0.7 * (v / peak) ** 0.5
                s.put(x + hour * wide, y + i, "█" * wide, mix(YELLOW, s.bg, share))
        for hour in (0, 6, 12, 18):
            s.put(x + hour * wide, y + 7, str(hour), s.dim)

    title, more = s.text(p.title, YELLOW, True), s.text(p.more)
    said = s.text(p.text, s.dim)
    rows = s.spare(title, said, (8, grid), more)
    if rows >= 7:
        s.flow([title, s.big([p.big], s.ink, rows), said, (8, grid), more])
    else:
        head = s.beside(p.big, s.ink, s.spare((8, grid), more), [(p.title, YELLOW, True), (p.text, s.dim, False)])
        s.flow([head, (8, grid), more])


def p_type(s, p, f):
    title, jokes = s.text(p.title, bold=True), s.text(p.text, bold=True)
    packages = None
    if p.rows:
        wide = max(14, min(18, (s.room - 18) // 3))
        after = s.left + 3 * (wide + 2) + 1
        label = wrap(p.more, s.w - s.left - after)

        def boxes(y):
            for i, (name, n) in enumerate(p.rows):
                x = s.left + i * (wide + 2)
                s.fill(x, y, wide, 2, INK)
                s.put(x + 1, y, clip(n, wide - 2), PAPER, True)
                s.put(x + 1, y + 1, clip(name, wide - 2), YELLOW)
            s.lines(y, label[:2], bold=True, x=after)

        packages = (2, boxes)
    s.flow([title, s.big(list(p.data["lines"]), s.ink, s.spare(title, jokes, packages)), jokes, packages])


def p_ritual(s, p, f):
    tall = 3 if s.roomy else 1
    words = [clip(p.data["first"], s.room - 4), clip(p.data["then"], s.room - 4)]

    def chip(x, y, word):
        s.fill(x, y, len(word) + 4, tall, INK)
        s.put(x + 2, y + tall // 2, word, PAPER, True)
        return x + len(word) + 4

    if len(words[0]) + len(words[1]) + 13 <= s.room:     # nebeneinander
        def pair(y):
            x = chip(s.left, y, words[0])
            s.put(x + 2, y + tall // 2, "→", INK, True)
            chip(x + 5, y, words[1])

        chips = [(tall, pair)]
    else:
        chips = [(tall, lambda y: chip(s.left, y, words[0])), one(lambda y: s.put(s.left + 2, y, "↓", INK, True)),
                 (tall, lambda y: chip(s.left, y, words[1]))]
    title, said, more = s.text(p.title, bold=True), s.text(p.text), s.text(p.more)
    s.flow([title, *chips, said, s.big([p.big], s.ink, s.spare(title, *chips, said, more)), more])


def p_vintage(s, p, f):
    (_, classic), (_, modern) = p.rows
    title = s.text([("" if p.title[0].endswith("-") else " ").join(p.title)], bold=True)
    said = s.text(p.text)

    def share(y):
        cut = round(s.room * p.data["share"] / 100)
        s.bar(s.left, y, cut, s.ink)
        s.bar(s.left + cut, y, s.room - cut, BLUE)
        s.put(s.left, y + 1, f"{p.rows[0][0]} {classic}", s.dim)
        label = f"{p.rows[1][0]} {modern}"
        s.put(s.w - s.left - len(label), y + 1, label, BLUE)

    more, formula = s.text(p.more), s.text([p.data["formula"]], s.dim)
    big = s.big([p.big], BLUE, s.spare(title, said, (2, share), more, formula))
    s.flow([title, big, said, (2, share), more, formula])


def p_archive(s, p, f):
    title, said = s.text(p.title, bold=True), s.text(p.text, s.dim)
    number = p.big.rstrip("×")

    def table(y):
        for i, (name, n) in enumerate(p.rows):
            count = f"{n}×"
            s.put(s.left, y + i, clip(name, min(40, s.room) - len(count) - 2))
            s.put(s.left + min(40, s.room) - len(count), y + i, count)

    name = one(lambda y: s.put(s.left, y, clip(f"×  {p.data['name']}", s.room), bold=True))
    rest = (len(p.rows), table)
    s.flow([title, s.big([number], YELLOW, s.spare(title, name, said, rest)), name, said, rest])


def calendar_cells(f):
    """[(Woche, Wochentag, benutzt)], als volles Rechteck samt der Tage neben dem Jahr."""
    start = dt.date(f["year"], 1, 1)
    first = start - dt.timedelta(start.weekday())
    weeks = ((dt.date(f["year"], 12, 31) - first).days // 7) + 1
    return [(week, day, (first + dt.timedelta(week * 7 + day)).isoformat() in f["per_day"])
            for week in range(weeks) for day in range(7)]


def p_memory(s, p, f):
    found = calendar_cells(f)
    weeks = found[-1][0] + 1
    wide = 2 if weeks * 2 - 1 <= s.room else 1

    def grid(y):
        for week, day, used in found:
            s.put(s.left + week * wide, y + day, "▆" if wide == 2 else "▪", RED if used else mix(s.ink, s.bg, 0.16))

    title = s.text([" ".join(p.title)], bold=True)
    said = s.text(p.text)
    tip = None
    if p.more:
        joined = "   ".join(p.more)
        rows = p.more if s.roomy or len(joined) + 4 > s.room else [joined]

        def box(y):
            for i, row in enumerate(rows):
                s.fill(s.left, y + i, max(map(len, rows)) + 4, 1, INK)
                s.put(s.left + 2, y + i, row, PAPER)

        tip = (len(rows), box)
    s.flow([title, s.big([p.big], RED, s.spare(title, (7, grid), said, tip)), (7, grid), said, tip])


def p_versus(s, p, f):
    before, now = str(p.data["year"]), str(f["year"])
    peak = max(max(a, b) for _, a, b in p.rows) or 1
    grey = mix(s.ink, s.bg, 0.45)

    def legend(y):
        x = s.left
        for color, label in ((grey, before), (s.ink, now), (RED, tr("{year}, mehr als {before}", year=now, before=before))):
            s.put(x, y, "■", color)
            s.put(x + 2, y, label)
            x += len(label) + 5

    def entry(name, old, new, tall):
        def paint(y):
            count = f"{old} → {new}"
            s.put(s.left, y, clip(name, s.room - len(count) - 2), bold=True)
            s.put(s.w - s.left - len(count), y, count)
            a, b = (max(1, round(s.room * v / peak)) if v else 0 for v in (old, new))
            color = RED if new > old else s.ink
            if tall:
                s.bar(s.left, y + 1, a, grey)
                s.bar(s.left, y + 2, b, color)
                return
            # eine Zeile für beide Balken: oben das Vorjahr, unten dieses Jahr
            ground = lambda col: s.cells[y + 1][col][2] if y + 1 < s.h and col < s.w else None
            for i in range(max(a, b)):
                col = s.left + i
                if i < a and i < b:
                    s.put(col, y + 1, "▀", grey, bg=color)
                else:
                    s.put(col, y + 1, "▀" if i < a else "▄", grey if i < a else color, bg=ground(col))

        return 3 if tall else 2, paint

    said, more = s.text(p.text), s.text(p.more, s.dim)
    title = s.text(p.title, bold=True)
    entries = [entry(*row, s.roomy) for row in p.rows]
    rows = s.spare(title, said, (1, legend), *entries, more)
    if rows >= 4:
        s.flow([title, s.big([p.big], BLUE, rows), said, (1, legend), *entries, more])
    else:
        table = stack([entry(*row, False) for row in p.rows])
        head = s.beside(p.big, BLUE, s.spare((1, legend), table, more), [(p.title, None, True), (p.text, None, False)])
        s.flow([head, (1, legend), table, more])


def p_fleet(s, p, f):
    total = f["commands"] or 1

    def entry(name, n, kind_name):
        def paint(y):
            s.put(s.left, y, clip(name, s.room - len(str(n)) - len(kind_name) - 6), bold=True)
            if kind_name:
                s.put(s.left + min(len(name), s.room - len(str(n)) - len(kind_name) - 6) + 3, y, kind_name, s.dim)
            s.put(s.w - s.left - len(str(n)), y, n, bold=True)
            s.bar(s.left, y + 1, max(1, round(s.room * n / total)), YELLOW, 1, mix(s.ink, s.bg, 0.15), s.room)

        return 2, paint

    title = s.text(p.title, bold=True)
    entries = [entry(*row) for row in p.rows]
    more = s.text(p.more + ([p.data["note"]] if p.data["note"] else []), s.dim)
    total_line = s.text([p.data["total"]], YELLOW, True)
    label = s.text(p.text, bold=True)
    rows = s.spare(title, label, *entries, total_line, more)
    if rows >= 4:
        s.flow([title, s.big([p.big], YELLOW, rows), label, *entries, total_line, more])
    else:
        table = stack(entries)
        head = s.beside(p.big, YELLOW, s.spare(table, total_line, more), [(p.title, None, True), (p.text, None, False)])
        s.flow([head, table, total_line, more])


def p_commits(s, p, f):
    label, where = p.text
    title = s.text([" ".join(p.title)], bold=True)
    named = s.text([label], bold=True)
    said = s.text([where], s.dim)
    split = None
    if p.rows:
        (agent_label, agent), (hand_label, hand) = p.rows

        def bar(y):
            cut = round(s.room * p.data["hand"] / 100)
            s.bar(s.left, y, s.room - cut, PAPER)
            s.bar(s.left + s.room - cut, y, cut, RED)
            s.put(s.left, y + 1, f"{agent_label} {agent}")
            end = f"{hand_label} {hand}"
            s.put(s.w - s.left - len(end), y + 1, end, RED, True)

        split = (2, bar)
    more = s.text(p.more)
    s.flow([title, s.big([p.big], YELLOW, s.spare(title, named, said, split, more)), named, said, split, more])


def p_machine(s, p, f):
    title = s.text([" ".join(p.title)], bold=True)
    named, said = s.text(p.text[:1], bold=True), s.text(p.text[1:])
    table = None
    if p.rows:
        wide = max(14, min(18, (s.room - 2) // 3))

        def boxes(y):
            for i, (name, n) in enumerate(p.rows):
                x = s.left + i * (wide + 1)
                s.fill(x, y, wide, 2, INK)
                s.put(x + 1, y, clip(n, wide - 2), PAPER, True)
                s.put(x + 1, y + 1, clip(name, wide - 2), YELLOW)

        table = (2, boxes)
    notes = [s.text(p.more, s.dim), s.text([p.data["note"]] if p.data["note"] else [], s.dim)]
    notes = [stack(notes)]      # je ein eigener Absatz, ohne Abstand dazwischen
    s.flow([title, s.big([p.big], BLUE, s.spare(title, named, said, table, *notes)), named, said, table, *notes])


def p_tips(s, p, f):
    def entry(i, big, head, rows):
        text = wrap(rows, s.room)

        def paint(y):
            color = (RED, BLUE, s.ink)[i]
            s.put(s.left, y, big, color, True)
            s.put(s.left + len(big) + 2, y, clip(head, s.room - len(big) - 2), bold=True)
            s.lines(y + 1, text)

        return 1 + len(text), paint

    s.flow([s.text([" ".join(p.title)], bold=True), *[entry(i, *row) for i, row in enumerate(p.rows)],
            s.text([p.data["note"]], s.dim)])


def p_receipt(s, p, f):
    wide = min(s.room, 76)
    x = (s.w - wide) // 2
    left_wide = max(18, min(26, wide // 3))
    rows = max(len(p.rows), len(p.more))
    pad = s.bottom - s.top >= rows + 9
    height = rows + (7 if pad else 4)

    def paint(y):
        s.fill(x, y, wide, height, WHITE)
        line = y + 1
        s.put(x + (wide - len(f"{p.title[0]} · {f['year']}")) // 2, line, f"{p.title[0]} · {f['year']}", INK, True)
        line += 1
        if pad:
            s.put(x + 2, line, "┄" * (wide - 4), GREY)
            line += 1
        for i in range(rows):
            if i < len(p.rows):
                name, n = p.rows[i]
                s.put(x + 2, line + i, clip(name, left_wide - len(str(n)) - 1), INK)
                s.put(x + 2 + left_wide - len(str(n)), line + i, n, INK)
            if i < len(p.more):
                label, value = p.more[i]
                start = x + left_wide + 5
                s.put(start, line + i, clip(label, x + wide - 2 - start - len(str(value)) - 1), INK)
                s.put(x + wide - 2 - len(str(value)), line + i, value, INK)
        line += rows
        if pad:
            s.put(x + 2, line, "┄" * (wide - 4), GREY)
            line += 2
        s.put(x + (wide - len(p.text[0])) // 2, line, p.text[0], GREY)

    hint = one(lambda y: s.center(y, tr("e schreibt SVG, PNG und HTML"), YELLOW))
    s.flow([(height, paint), hint if pad else None])


def quiz_options(f):
    """Vier Namen, einer davon der häufigste; None bei zu wenigen Programmen."""
    if len(f["top"]) < 4:
        return None
    pick = random.Random(f["year"] * 100000 + f["commands"])
    options = [f["top"][0], *pick.sample(f["top"][1:], 3)]
    pick.shuffle(options)
    return options


def p_quiz(s, p, f, answer):
    options = quiz_options(f)
    best = max(n for _, n in options)

    def choice(i, name, n):
        def paint(y):
            mark, color, fill = " ", s.ink, mix(s.ink, s.bg, 0.08)
            if answer is not None:
                if n == best:
                    mark, color, fill = "✓", PAPER, GREEN
                elif i == answer:
                    mark, color, fill = "✘", PAPER, RED
                else:
                    color = s.dim
            wide = min(s.room, 60)
            count = f"{n}×" if answer is not None else ""
            s.fill(s.left, y, wide, rows, fill)
            line = y + rows // 2
            s.put(s.left + 1, line, f"{mark} {'abcd'[i]})  {clip(name, wide - len(count) - 12)}", color, True)
            if count:
                s.put(s.left + wide - len(count) - 2, line, count, color, True)

        return rows, paint

    rows = 3 if s.bottom - s.top >= 22 else 1
    if answer is None:
        verdict, color = tr("Taste a, b, c oder d"), s.dim
    elif options[answer][1] == best:
        verdict, color = tr("Richtig. Du kennst dich."), GREEN
    else:
        verdict, color = tr("Daneben. Deine Finger wissen mehr als du."), RED
    s.flow([s.text([tr("Kurzes Quiz")], s.dim), s.text([tr("Welches Programm hast du am häufigsten getippt?")], bold=True),
            *[choice(i, name, n) for i, (name, n) in enumerate(options)], s.text([verdict], color, True)])


PAGES = {"cover": p_cover, "zahlen": p_numbers, "top": p_top, "uhr": p_week, "typ": p_type, "ritual": p_ritual,
         "jahrgang": p_vintage, "archiv": p_archive, "gedaechtnis": p_memory, "vorjahr": p_versus,
         "rechner": p_fleet, "commits": p_commits, "maschine": p_machine, "tipps": p_tips,
         "bon": p_receipt}


def slides(facts):
    """Die Seiten der Story, mit dem Quiz vor der Rangliste."""
    pages = story.build(facts)
    names = [p.name for p in pages]
    if "top" in names and quiz_options(facts):
        pages.insert(names.index("top"), story.Page("quiz", "QUIZ"))
    return pages


def draw(page, facts, w, h, number=1, total=1, answer=None):
    theme = PAGE_THEMES.get(page.name, "paper")
    s = Sheet(w, h, theme, number, total, page.kicker, facts["year"])
    if page.name == "quiz":
        p_quiz(s, page, facts, answer)
    else:
        PAGES[page.name](s, page, facts)
    return s
