"""Die Oberfläche im Terminal: Story, Pult, Quellen und Tipps. Braucht Textual."""
import datetime as dt
import os
import subprocess

from rich.segment import Segment
from rich.style import Style
from rich.table import Table
from rich.text import Text
from textual.app import App
from textual.binding import Binding
from textual.containers import Container, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.strip import Strip
from textual.widget import Widget
from textual.widgets import ContentSwitcher, Footer, Static

from . import story
from .aliases import defined, suggest
from . import repair
from .check import RC, inspect, pace, rc_name, shells as check_shells, write_rc
from .export import export, renderer
from .facts import build
from .i18n import tr, weekdays
from .privacy import anonymize
from .sheet import draw, quiz_options, slides  # noqa: F401  (quiz_options auch für Tests)
from . import remix
from .tips import habit_tips

INK, PAPER, RED, YELLOW, GREEN, BLUE, DIM = "#17150f", "#f4efe2", "#ff5a33", "#ffc421", "#9fd28a", "#7d92ff", "#8d877a"
HEAT = ["#4a463c", "#6b5a1e", "#a8861f", "#d9a81f", YELLOW]
WIDE = 120          # ab dieser Breite hat das Pult zwei Spalten
MARKS = {"danger": ("●", RED), "risk": ("▲", YELLOW), "comfort": ("◆", GREEN)}


def join(*parts):
    t = Text()
    for part in parts:
        if isinstance(part, str):
            t.append(part)
        else:
            t.append_text(part)
    return t


def said(rows, style=""):
    return Text("\n".join(rows), style)


def bars(rows, size, first=RED, rest=PAPER, number=False, gap=0):
    t = Text()
    if not rows:
        return Text(tr("nichts"), DIM)
    peak = max(n for _, n in rows) or 1
    label = min(22, max(len(k) for k, _ in rows))
    for i, (name, n) in enumerate(rows):
        color = first if i == 0 else rest
        cells = n / peak * size
        prefix = f"{i + 1:>2}. " if number else ""
        t.append(f"{prefix}{name[:label]:<{label}}  ", f"bold {color}")
        t.append("█" * int(cells) + " ▏▎▍▌▋▊▉"[int(cells % 1 * 8)].strip(), color)
        t.append(f" {n}", color)
        if i < len(rows) - 1:
            t.append("\n" * (1 + gap))
    return t


def pairs(rows, width=30):
    return said([f"{k:<{width}}{v:>6}" for k, v in rows]) if rows else Text(tr("nichts"), DIM)


def heatmap(f):
    peak = max(map(max, f["heat"])) or 1
    t = Text("    0     3     6     9     12    15    18    21\n", DIM)
    for i, (name, row) in enumerate(zip(weekdays(), f["heat"])):
        t.append(f"{name}  ", DIM)
        for v in row:
            level = 0 if not v else 1 + min(3, int((v / peak) ** 0.5 * 4))
            t.append("██" if level else "··", HEAT[level])
        if i < 6:
            t.append("\n")
    return t


# ---- Tipps -----------------------------------------------------------------

def tip_list(found, selected):
    table = Table.grid(expand=True, padding=(0, 1))
    table.add_column(width=1)
    table.add_column(ratio=1, no_wrap=True, overflow="ellipsis")
    table.add_column(justify="right", no_wrap=True)
    for i, tip in enumerate(found):
        mark, color = MARKS[tip.level]
        table.add_row(Text(mark, color), Text(tip.title, "bold" if i == selected else ""), Text(tip.count, YELLOW),
                      style="on #35311f" if i == selected else "")
    return table


def tip_detail(tip, reveal=False):
    parts = Table.grid()

    def block(title, rows):
        if rows:
            parts.add_row(Text(title, f"bold {YELLOW}"))
            for row in rows:
                parts.add_row(Text(row, GREEN if row.startswith("$ ") else ""))

    if tip.items:
        parts.add_row(Text(tr("Fundstellen (Werte sichtbar)") if reveal else tr("Fundstellen (Werte verdeckt)"), f"bold {YELLOW}"))
        for base, shown, real, n, ts in tip.items[:15]:
            head = Text(base, DIM)
            if n > 1:
                head.append(f" · {n}×", DIM)
            if ts:
                head.append(" · " + tr("zuletzt {day}", day=dt.date.fromtimestamp(ts).strftime("%d.%m.%Y")), DIM)
            parts.add_row(head)
            line = Text("  ", overflow="fold")
            before, _, after = shown.partition("••••••")
            line.append(before, PAPER)
            line.append(real if reveal else "••••••", f"bold {RED}")
            line.append(after, PAPER)
            parts.add_row(line)
        if len(tip.items) > 15:
            parts.add_row(Text(tr("… und {n} weitere", n=len(tip.items) - 15), DIM))
        parts.add_row(Text(tr("w deckt die Werte auf, sie stehen nur hier im Terminal.") if not reveal else tr("w verdeckt die Werte wieder."), DIM))
    if tip.found:
        parts.add_row(Text(tr("Fundstellen (Werte verdeckt)") if tip.key == "geheim" else tr("Dateien"), f"bold {YELLOW}"))
        lines = Table.grid(padding=(0, 2))
        lines.add_column(style=DIM, no_wrap=True, overflow="ellipsis", max_width=28)
        lines.add_column()
        for where, line in tip.found[:12]:
            lines.add_row(where, line)
        parts.add_row(lines)
    for title, rows in tip.sections:
        block(title, rows)
    block(tr("Warum"), tip.rows and [" ".join(tip.rows)])
    block(tr("Jetzt"), tip.now)
    block(tr("Künftig") if tip.key == "geheim" else tr("So geht es"), tip.later)
    if tip.note:
        parts.add_row(Text(tip.note, DIM))
    return parts


# ---- Story -----------------------------------------------------------------

class Blatt(Widget):
    """Zeigt das Blatt, das die App für die aktuelle Seite zeichnet."""

    def __init__(self, paint, **kwargs):
        super().__init__(**kwargs)
        self.paint = paint          # (Breite, Höhe) -> Sheet
        self.sheet = None
        self.version = 0
        self.drawn = None

    def redraw(self):
        self.version += 1
        self.refresh()

    def render_line(self, y):
        key = (self.version, self.size)
        if self.drawn != key:
            self.drawn, self.sheet = key, self.paint(*self.size)
        if y >= len(self.sheet.cells):
            return Strip.blank(self.size.width)
        return Strip([Segment(ch, Style(color=fg, bgcolor=bg, bold=bold)) for ch, fg, bg, bold in self.sheet.cells[y]])



# ---- Bereinigen ------------------------------------------------------------

class Dialog(ModalScreen):
    """Fragt vor einer Änderung an den Dateien des Benutzers. Alles andere in der TUI liest nur."""
    DEFAULT_CSS = f"""
    Dialog {{ align: center middle; background: #000000aa; }}
    #box {{ width: 76; max-width: 96%; height: auto; max-height: 94%; border: round {YELLOW}; background: {INK}; padding: 0 2; }}
    """
    BINDINGS = [Binding("n,escape", "close", show=False), Binding("enter", "enter", show=False)]
    title = ""

    def compose(self):
        box = VerticalScroll(Static(self.body(), id="text"), id="box")
        box.border_title = self.title
        yield box

    def refresh_text(self):
        self.query_one("#text", Static).update(self.body())
        self.query_one("#box").border_title = self.title

    def body(self):
        return Text()

    def action_close(self):
        self.dismiss(self.result())

    def action_enter(self):
        if getattr(self, "done", False):
            self.action_close()

    def result(self):
        return None


def tilde(path, home):
    home = os.path.realpath(home) if home else ""
    return "~" + path[len(home):] if home and path.startswith(home + os.sep) else path


def keys(*pairs):
    t = Text()
    for i, (key, label) in enumerate(pairs):
        t.append(("     " if i else "") + key, f"bold {YELLOW}")
        t.append(": " + label, PAPER)
    return t


class Aufraeumen(Dialog):
    """Zeilen mit Geheimnissen entfernen, alte Kopien löschen."""
    BINDINGS = [Binding("up", "move(-1)", show=False), Binding("down", "move(1)", show=False),
                Binding("space", "toggle", show=False), Binding("v", "lines", show=False), Binding("j", "run", show=False)]

    def __init__(self, jobs, home, others, shell):
        super().__init__()
        self.title = tr("Bereinigen: Passwörter in der History")
        self.jobs, self.home, self.others, self.shell = jobs, home, others, shell
        self.cursor, self.lines, self.done, self.results = 0, False, False, []

    def body(self):
        t = Text()
        if self.done:
            t.append(tr("Bereinigt.") + "\n\n", f"bold {GREEN}")
            for job, outcome, error in self.results:
                t.append(tilde(job.path, self.home), PAPER)
                if error:
                    t.append("  " + tr("Fehler: {error}", error=error) + "\n", RED)
                elif job.kind == "delete":
                    t.append("  " + tr("gelöscht") + "\n", DIM)
                else:
                    t.append("  " + tr("{n} Zeilen entfernt, {k} behalten", n=outcome[0], k=outcome[1]) + "\n", DIM)
            if not self.results:
                t.append(tr("Nichts gewählt, nichts geändert.") + "\n", DIM)
            t.append("\n" + tr("Noch zu tun, das kann Histreel nicht:") + "\n", f"bold {YELLOW}")
            t.append(tr("Die Passwörter und Tokens selbst ändern.") + "\n", PAPER)
            t.append(tr("Sie gelten als bekannt, auch ohne die Zeilen.") + "\n", DIM)
            if self.shell == "bash":
                t.append("\n" + tr("In dem Terminal, aus dem du Histreel gestartet hast:") + "\n", PAPER)
                t.append("  history -c; history -r\n", GREEN)
                t.append(tr("Sonst kann bash beim Beenden die Zeilen aus dem Speicher zurückschreiben.") + "\n", DIM)
            t.append("\n")
            t.append_text(keys(("Enter", tr("schließen"))))
            return t
        t.append(tr("Das ändert deine History-Dateien.") + "\n", f"bold {YELLOW}")
        if self.others:
            t.append(tr("Vorher: andere Terminals schließen, {n} Shells laufen noch.", n=self.others) + "\n", f"bold {RED}")
        else:
            t.append(tr("Andere laufende Shells habe ich nicht gefunden.") + "\n", GREEN)
        t.append(tr("Offene Terminals können beim Beenden Zeilen aus dem Speicher zurückschreiben.") + "\n\n", DIM)
        for i, job in enumerate(self.jobs):
            row = "bold" if i == self.cursor else ""
            t.append("› " if i == self.cursor else "  ", YELLOW)
            t.append("[x] " if job.chosen else "[ ] ", GREEN if job.chosen else DIM)
            t.append(tilde(job.path, self.home) + "\n", f"{row} {PAPER}".strip())
            if job.note:
                what = job.note
            elif job.kind == "delete":
                what = (tr("alte Kopie mit {n} Einträgen, ganze Datei löschen", n=job.remove) if job.secrets
                        else tr("alte Kopie ohne Geheimnis, {n} Einträge, ganze Datei löschen", n=job.remove))
            else:
                what = tr("{n} Zeilen mit Passwort oder Token entfernen", n=job.remove)
            t.append("      " + what + "\n", DIM)
            if self.lines:
                for line in job.shown[:5]:
                    one = " ".join(line.split())
                    t.append("      " + (one if len(one) <= 62 else one[:61] + "…") + "\n", DIM)
                if len(job.shown) > 5:
                    t.append("      " + tr("… und {n} weitere", n=len(job.shown) - 5) + "\n", DIM)
        t.append("\n" + tr("Sicherung: keine. Sie würde die Passwörter behalten.") + "\n", DIM)
        t.append(tr("Die Datei bleibt privat (0600). Nichts anderes wird angefasst.") + "\n\n", DIM)
        t.append_text(keys((tr("Leertaste"), tr("wählen")), ("v", tr("Zeilen ansehen"))))
        t.append("\n")
        t.append_text(keys(("j", tr("Bereinigen")), ("n", tr("Abbrechen"))))
        return t

    def action_move(self, delta):
        if not self.done and self.jobs:
            self.cursor = (self.cursor + delta) % len(self.jobs)
            self.refresh_text()

    def action_toggle(self):
        if self.done or not self.jobs or self.jobs[self.cursor].note:
            return
        job = self.jobs[self.cursor]
        job.chosen = not job.chosen
        self.refresh_text()

    def action_lines(self):
        if not self.done:
            self.lines = not self.lines
            self.refresh_text()

    def action_run(self):
        if self.done:
            return
        for job in self.jobs:
            if not job.chosen or job.note:
                continue
            try:
                self.results.append((job, repair.apply(job), ""))
            except OSError as error:
                self.results.append((job, None, error.strerror or str(error)))
        self.done = True
        self.title = tr("Bereinigt")
        self.refresh_text()

    def action_close(self):
        self.dismiss(bool(self.done and self.results))

    def result(self):
        return bool(self.done and self.results)


class Schreiben(Dialog):
    """Den Vorschlag aus „Quellen“ in die rc-Dateien schreiben."""
    BINDINGS = [Binding("j", "run", show=False)]

    def __init__(self, checks, home, per_day, shells, dated=()):
        super().__init__()
        self.title = tr("History-Einstellungen schreiben")
        self.checks, self.home, self.per_day, self.shells, self.dated = checks, home, per_day, shells, dated
        self.done, self.written, self.error = False, [], ""

    def body(self):
        t = Text()
        if self.done:
            t.append((tr("Geschrieben.") if not self.error else tr("Fehler: {error}", error=self.error)) + "\n\n",
                     f"bold {GREEN}" if not self.error else f"bold {RED}")
            for path, backup in self.written:
                t.append(tilde(path, self.home) + "\n", PAPER)
                if backup:
                    t.append("  " + tr("alte Fassung: {path}", path=tilde(backup, self.home)) + "\n", DIM)
            t.append("\n" + tr("Gilt für neue Terminals.") + "\n\n", DIM)
            t.append_text(keys(("Enter", tr("schließen"))))
            return t
        t.append(tr("Das ändert deine Shell-Einstellungen.") + "\n", f"bold {YELLOW}")
        t.append(tr("Geschrieben wird der Vorschlag aus „Quellen“, die alte Datei bleibt als Sicherung daneben.") + "\n\n", DIM)
        for rc, _, diff in self.checks:
            if not diff:
                continue
            t.append(f"~/{rc}\n", PAPER)
            for line in diff.splitlines()[2:]:
                if line.startswith(("+", "-")):
                    t.append("  " + line + "\n", GREEN if line.startswith("+") else RED)
        t.append("\n")
        t.append_text(keys(("j", tr("Schreiben")), ("n", tr("Abbrechen"))))
        return t

    def action_run(self):
        if self.done:
            return
        for shell in self.shells:
            try:
                done = write_rc(self.home, shell, self.per_day, shell in self.dated)
            except OSError as error:
                self.error = error.strerror or str(error)
                break
            if done:
                self.written.append(done)
        self.done = True
        self.title = tr("Geschrieben")
        self.refresh_text()

    def result(self):
        return bool(self.done and self.written)


# ---- App -------------------------------------------------------------------

class _Histreel(App):
    TITLE = "histreel"
    ENABLE_COMMAND_PALETTE = False
    CSS = f"""
    Screen {{ background: {INK}; color: {PAPER}; }}
    #kopf {{ height: 1; padding: 0 2; }}
    ContentSwitcher {{ height: 1fr; }}
    #blatt {{ width: 100%; height: 1fr; }}
    #pult {{ padding: 0 1; }}
    #raster {{ layout: grid; grid-size: 1; grid-rows: auto; height: auto; }}
    #raster.breit {{ grid-size: 2; grid-gutter: 0 1; }}
    .spalte {{ height: auto; }}
    .p {{ border: round #5a5547; border-title-color: {YELLOW}; padding: 0 2; height: auto; }}
    #tippbox {{ height: 1fr; min-height: 5; scrollbar-size-vertical: 1; }}
    #tippliste {{ max-height: 45%; scrollbar-size-vertical: 1; }}
    Footer {{ background: #2b281f; }}
    """
    def __init__(self, cleaned, year, system=None, git=None, outdir=".", home=None, unreadable=None, private=(), examples=(), jobs=None, rescan=None):
        """system, git: Funktionen Jahr -> Zahlen (git dauert und läuft nebenher)."""
        super().__init__()
        self.cleaned = cleaned
        self.private = list(private)     # Sicherheitsfunde: nur anzeigen, nie exportieren
        self.examples = list(examples)   # tldr-Beispiele, stehen hinter den Tipps
        self.tip = 0
        self.system = system or (lambda _: {})
        self.git = git or (lambda _: None)
        self.outdir = outdir
        self.home = home
        self.unreadable = unreadable
        self.years = sorted({dt.datetime.fromtimestamp(ts).year for ts, _ in cleaned.timed})
        self.year = year
        self.masked = False
        self.reveal = False
        self.show_diff = False
        self.page = 0
        self.answer = None
        self.remix = {}      # Seite -> gewählte Fassung der Sprüche
        self.system_cache = {}
        self.git_cache = {}
        self.cache = {}
        self.per_day = pace(cleaned)
        self.shells, self.dated = check_shells(cleaned, home) if home else [], cleaned.dated()
        self.checks = inspect(home, self.shells, self.per_day, self.dated) if home else []
        self.jobs, self.rescan = jobs, rescan      # nur fürs eigene Home: Bereinigen und Schreiben
        self.existing = defined(home) if home else set()

    # Daten
    def facts(self):
        if self.year not in self.cache:
            if self.year not in self.system_cache:
                self.system_cache[self.year] = self.system(self.year)
            self.cache[self.year] = build(self.cleaned, self.year, git=self.git_cache.get(self.year),
                                          **self.system_cache[self.year])
        f = self.cache[self.year]
        return {**(anonymize(f) if self.masked else f), "remix": dict(self.remix)}

    def load_git(self, year):
        if year not in self.git_cache:
            self.run_worker(lambda: self.call_from_thread(self.got_git, year, self.git(year)),
                            thread=True, group="git")

    def got_git(self, year, numbers):
        self.git_cache[year] = numbers
        self.cache.pop(year, None)
        self.refresh_all()

    def slides(self):
        return slides(self.facts())

    # Aufbau
    def compose(self):
        yield Static(id="kopf")
        with ContentSwitcher(initial="story"):
            with Vertical(id="story"):
                yield Blatt(self.paint, id="blatt")
            with VerticalScroll(id="pult"):
                with Container(id="raster"):
                    with Vertical(classes="spalte"):
                        for key in ("top", "pakete", "befehle", "archiv"):
                            yield Static(id=f"p-{key}", classes="p")
                    with Vertical(classes="spalte"):
                        for key in ("uhr", "rituale", "git", "rechner", "alias", "abdeckung"):
                            yield Static(id=f"p-{key}", classes="p")
            with VerticalScroll(id="quellen"):
                for key in ("quellen", "weitere", "pruefung"):
                    yield Static(id=f"p-{key}", classes="p")
            with Vertical(id="tipps"):
                with VerticalScroll(id="tippliste", classes="p"):
                    yield Static(id="p-tippliste")
                # der Kasten bleibt ganz, sein Inhalt rollt
                with VerticalScroll(id="tippbox", classes="p"):
                    yield Static(id="p-tipp")
        yield Footer()

    def on_mount(self):
        self.refresh_all()
        self.load_git(self.year)

    def on_resize(self, event):
        self.query_one("#raster").set_class(event.size.width >= WIDE, "breit")

    # Anzeige
    def refresh_all(self):
        self.show_head()
        self.show_slide()
        self.show_board()
        self.show_sources()
        self.show_tips()

    def show_head(self):
        current = self.query_one(ContentSwitcher).current
        t = Text.assemble(("HISTREEL ", f"bold {RED}"), (f"{self.year}   ", PAPER))
        for key, label in (("story", tr("1 Story")), ("pult", tr("2 Pult")), ("quellen", tr("3 Quellen")), ("tipps", tr("4 Tipps"))):
            t.append(f" {label} ", f"bold {INK} on {YELLOW}" if key == current else DIM)
        if self.masked:
            t.append("   " + tr("Namen verborgen"), GREEN)
        self.query_one("#kopf", Static).update(t)

    def paint(self, width, height):
        found = self.slides()
        self.page = max(0, min(self.page, len(found) - 1))
        return draw(found[self.page], self.facts(), width, height, self.page + 1, len(found), self.answer)

    def show_slide(self):
        self.page = max(0, min(self.page, len(self.slides()) - 1))
        self.query_one("#blatt", Blatt).redraw()

    def panel(self, key, title, content):
        w = self.query_one(f"#p-{key}", Static)
        w.border_title = title
        w.display = content is not None
        if content is not None:
            w.update(content)

    def show_board(self):
        f = self.facts()
        pk = f["packages"]
        self.panel("top", tr("Top-Programme"), bars(f["top"], 24, number=True))
        self.panel("uhr", tr("Woche × Stunde"), heatmap(f))
        self.panel("rituale", tr("Was worauf folgt"), pairs(f["follows"], 36))
        self.panel("befehle", tr("Unterbefehle"), pairs(f["subcommands"], 28))
        self.panel("pakete", tr("Pakete"), None if not pk else pairs(
            [(tr("installiert"), pk["installed"]), (tr("aktualisiert"), pk["upgraded"]), (tr("entfernt"), pk["removed"])], 28))
        self.panel("archiv", tr("Archiv ohne Datum"), pairs(f["archive"]["top"], 28))
        g = f["git"]
        self.panel("git", story.since(f, "git", g and g["since"]), None if not g else pairs(
            [(tr("eigene Commits"), g["commits"]), (tr("davon mit Claude"), g["with_agent"]),
             (tr("von Hand"), g["commits"] - g["with_agent"]), (tr("Repos"), g["repos"])], 28))
        rows = []
        if f["boots"]:
            rows += [(tr("Neustarts"), f["boots"]["boots"]), (tr("längste Laufzeit (Stunden)"), f["boots"]["longest_hours"])]
        if f["flatpak"]:
            rows += [(tr("Flatpak-Apps installiert"), f["flatpak"]["installed"]),
                     (tr("Flatpak-Apps aktualisiert"), f["flatpak"]["updated"]),
                     (tr("Laufzeiten geholt"), f["flatpak"]["runtimes"])]
        journal_start = (f["boots"] or f["flatpak"] or {}).get("since")
        self.panel("rechner", story.since(f, tr("Rechner"), journal_start), pairs(rows, 28) if rows else None)
        self.panel("alias", tr("Alias-Vorschläge"), self.alias_panel())
        done = round(f["days"] / 365 * 40)
        self.panel("abdeckung", tr("Abdeckung"), Text.assemble(("█" * done, RED), ("░" * (40 - done), DIM),
                                                           "  " + tr("{n}/365 Tage", n=f["days"])))

    def show_sources(self):
        table = Table(box=None, expand=True, header_style=f"bold {YELLOW}", padding=(0, 1))
        table.add_column(tr("Quelle"), overflow="ellipsis", no_wrap=True, ratio=1)
        for name in (tr("Einträge"), tr("datiert"), tr("Maschine"), "Claude", tr("Import"), tr("ohne Zeit")):
            table.add_column(name, justify="right", no_wrap=True)
        for q in self.cleaned.stats:
            name = os.path.basename(q["path"])
            table.add_row(name, str(q["entries"]), Text(str(q["timed"]), GREEN if q["timed"] else RED),
                          str(q["machine"]), str(q["claude"]), str(q["burst"]), str(q["undated"]))
        legend = Table.grid(padding=(0, 2))
        legend.add_column(style=YELLOW, no_wrap=True)
        legend.add_column()
        legend.add_row(tr("datiert"), tr("zählt für sein Jahr"))
        legend.add_row(tr("Maschine"), tr("von Terminal-Einbindung oder Agent geschrieben, zählt nicht"))
        legend.add_row("Claude", tr("von Claude ins Terminal geschickt, zählt nicht"))
        legend.add_row(tr("Import"), tr("auf einen Schlag übernommen, nur im Archiv"))
        legend.add_row(tr("ohne Zeit"), tr("kein Zeitstempel, nur im Archiv"))
        layout = Table.grid()
        layout.add_row(table)
        layout.add_row("")
        layout.add_row(legend)
        self.panel("quellen", tr("Woher die Zahlen kommen"), layout)
        self.show_more_sources()
        self.show_checks()

    def tips(self):
        return self.private + habit_tips(self.facts().get("habits")) + self.examples

    def show_tips(self):
        found = self.tips()
        if not found:
            self.query_one("#tippliste").border_title = tr("Tipps")
            self.query_one("#p-tippliste", Static).update(Text(tr("Nichts zu bemängeln."), GREEN))
            self.query_one("#tippbox").display = False
            return
        self.tip = max(0, min(self.tip, len(found) - 1))
        count = tr("1 Tipp für dein Terminal") if len(found) == 1 else tr("{n} Tipps für dein Terminal", n=len(found))
        lst = self.query_one("#tippliste")
        lst.border_title = count
        self.query_one("#p-tippliste", Static).update(tip_list(found, self.tip))
        height = max(1, lst.content_size.height)      # die Auswahl bleibt im Bild
        if self.tip < lst.scroll_y:
            lst.scroll_to(y=self.tip, animate=False)
        elif self.tip >= lst.scroll_y + height:
            lst.scroll_to(y=self.tip - height + 1, animate=False)
        box = self.query_one("#tippbox")
        box.display, box.border_title = True, found[self.tip].title
        self.query_one("#p-tipp", Static).update(tip_detail(found[self.tip], self.reveal))

    def action_tip(self, delta):
        self.tip += delta
        self.show_tips()
        self.query_one("#tippbox").scroll_home(animate=False)

    def on_click(self, event):
        if getattr(event.widget, "id", None) == "kopf":       # Reiter anklicken
            x = event.x - 2 - len(f"HISTREEL {self.year}   ")
            for key, label in (("story", tr("1 Story")), ("pult", tr("2 Pult")), ("quellen", tr("3 Quellen")), ("tipps", tr("4 Tipps"))):
                if 0 <= x < len(label) + 2:
                    return self.action_view(key)
                x -= len(label) + 2
        if getattr(event.widget, "id", None) == "p-tippliste" and self.current_view() == "tipps":
            self.tip = event.y          # eine Zeile je Tipp
            self.show_tips()

    def action_reveal(self):
        self.reveal = not self.reveal
        self.show_tips()

    def action_detail(self, delta):
        box = self.query_one("#tippbox")
        (box.scroll_page_down if delta > 0 else box.scroll_page_up)(animate=False)

    def alias_panel(self):
        found = suggest(self.cleaned, self.year, self.existing)
        if not found:
            return None
        if self.masked:    # die Zeilen enthalten Argumente
            return Text(tr("verborgen, n zeigt sie"), DIM)
        t = Text()
        for name, line, times, saved in found:
            short = line if len(line) <= 44 else line[:43] + "…"
            t.append(f"alias {name}=", YELLOW)
            t.append(f"'{short}'\n", PAPER)
            t.append("      " + tr("{times}× getippt, {saved} Anschläge gespart", times=times, saved=saved) + "\n", DIM)
        t.right_crop(1)
        return t

    def show_more_sources(self):
        f = self.facts()
        table = Table.grid(padding=(0, 3))
        package = (f["packages"] or {}).get("source") or self.unreadable
        for name, key in ((package or tr("Paketlog"), "packages"), ("git", "git"), (tr("Journal: Starts"), "boots"),
                          (tr("Journal: Flatpak"), "flatpak")):
            found = f[key]
            waiting = key == "git" and self.year not in self.git_cache
            if key == "packages" and not found and self.unreadable:
                table.add_row(name, Text(tr("nicht lesbar"), RED))
                continue
            table.add_row(name, Text(tr("seit {day}", day=story.day(found["since"])), GREEN) if found
                          else Text(tr("wird gelesen …") if waiting else tr("nichts"), DIM))
        self.panel("weitere", tr("Weitere Quellen"), table)

    def show_checks(self):
        if not self.checks:
            return self.panel("pruefung", "", None)
        t = Text()
        for rc, findings, diff in self.checks:
            t.append(f"~/{rc}\n", DIM)
            for ok, sentence in findings:
                t.append("✓ " if ok else "✘ ", GREEN if ok else RED)
                t.append(sentence + "\n", PAPER)
            if diff and self.show_diff:
                t.append("\n")
                for line in diff.splitlines():
                    color = GREEN if line.startswith("+") else RED if line.startswith("-") else DIM
                    t.append(line + "\n", color)
        if any(diff for _, _, diff in self.checks):
            t.append("\n" + (tr("d zeigt oder verbirgt den Diff, s schreibt ihn mit Sicherung.") if self.jobs
                             else tr("d zeigt oder verbirgt den Diff. Geschrieben wird nichts.")), YELLOW)
        else:
            t.right_crop(1)
        self.panel("pruefung", tr("Damit {year} vollständig wird", year=dt.date.today().year + 1), t)

    # Tasten
    def current_view(self):
        return self.query_one(ContentSwitcher).current

    def check_action(self, action, parameters):
        if self.is_mounted and isinstance(self.screen, ModalScreen):
            return False                # im Dialog gelten nur dessen Tasten
        if action == "clean" and self.is_mounted:
            found = self.tips()
            return bool(self.jobs) and self.current_view() == "tipps" and bool(found) and found[self.tip].key in ("geheim", "kopien")
        if action == "write" and self.is_mounted:
            return bool(self.jobs) and self.current_view() == "quellen" and any(diff for _, _, diff in self.checks)
        if action in ("step", "answer", "remix") and self.is_mounted:
            return self.current_view() == "story"
        if action == "reveal" and self.is_mounted:
            return self.current_view() == "tipps" and any(t.items for t in self.tips())
        if action in ("tip", "detail") and self.is_mounted:
            return self.current_view() == "tipps"
        if action == "diff" and self.is_mounted:
            return self.current_view() == "quellen" and any(diff for _, _, diff in self.checks)
        return True

    def action_next_view(self, step):
        names = ["story", "pult", "quellen", "tipps"]
        self.action_view(names[(names.index(self.current_view()) + step) % len(names)])

    def action_view(self, name):
        self.query_one(ContentSwitcher).current = name
        self.refresh_bindings()
        if name != "story":
            self.query_one("#tippbox" if name == "tipps" else f"#{name}").focus()
        self.show_head()

    def action_clean(self):
        jobs = self.jobs()
        if not jobs:
            return self.notify(tr("Nichts zu bereinigen."))

        def after(changed):
            if changed:
                self.private = self.rescan()
                self.tip = 0
                self.show_tips()

        self.push_screen(Aufraeumen(jobs, self.home, repair.other_shells(), repair.own_shell()), after)

    def action_write(self):
        changed_rc = {name for name, _, diff in self.checks if diff}
        shells = [shell for shell in self.shells if shell in RC and rc_name(self.home, shell) in changed_rc]

        def after(changed):
            if changed:
                self.checks = inspect(self.home, self.shells, self.per_day, self.dated)
                self.show_checks()

        self.push_screen(Schreiben(self.checks, self.home, self.per_day, shells, self.dated), after)

    def action_diff(self):
        self.show_diff = not self.show_diff
        self.show_checks()

    def action_step(self, delta):
        if self.current_view() == "story":
            self.page += delta
            self.show_slide()

    def action_answer(self, index):
        if self.current_view() == "story" and self.slides()[self.page].name == "quiz" and self.answer is None:
            self.answer = index
            self.show_slide()

    def action_remix(self):
        if self.current_view() != "story":
            return
        name = self.slides()[self.page].name
        if name in remix.PAGES:
            self.remix[name] = (self.remix.get(name, 0) + 1) % remix.COUNT
            self.show_slide()

    def action_year(self):
        if len(self.years) < 2:
            self.notify(tr("Nur ein Jahr mit datierten Befehlen."))
            return
        self.year = self.years[(self.years.index(self.year) + 1) % len(self.years)]
        self.page, self.answer = 0, None
        self.refresh_all()
        self.load_git(self.year)

    def action_mask(self):
        self.masked = not self.masked
        self.refresh_all()

    def action_export(self):
        """Schreibt immer die Fassung zum Teilen, also mit ersetzten Namen."""
        was, self.masked = self.masked, True
        facts, self.masked = self.facts(), was
        year = self.year
        target = os.path.abspath(os.path.join(self.outdir, f"histreel-{self.year}"))
        self.notify(tr("Export läuft …"), timeout=3)
        # PNG rendern dauert ein paar Sekunden, die Oberfläche bleibt dabei bedienbar
        self.run_worker(lambda: self.write_export(facts, year, target), thread=True, group="export", exclusive=True)

    def write_export(self, facts, year, target):
        if not facts["git"]:    # git wird vielleicht noch gelesen
            facts = {**facts, "git": self.git_cache[year] if year in self.git_cache else self.git(year)}
        png = renderer() is not None
        try:
            export(facts, target, png=png)
        except (OSError, subprocess.CalledProcessError) as error:
            self.call_from_thread(self.notify, str(error), severity="error")
            return
        kinds = tr("SVG, PNG und HTML") if png else tr("SVG und HTML (für PNG fehlt resvg oder rsvg-convert)")
        self.call_from_thread(self.notify, tr("{kinds} zum Teilen geschrieben, eigene Namen ersetzt:", kinds=kinds) + f"\n{target}",
                              timeout=8)


def bindings():
    return [
        Binding("1", "view('story')", tr("Story"), show=False),
        Binding("2", "view('pult')", tr("Pult"), show=False),
        Binding("3", "view('quellen')", tr("Quellen"), show=False),
        Binding("4", "view('tipps')", tr("Tipps"), show=False),
        Binding("tab", "next_view(1)", tr("Ansicht"), key_display="Tab", priority=True),
        Binding("shift+tab", "next_view(-1)", tr("Ansicht"), show=False, priority=True),
        Binding("up", "tip(-1)", tr("Tipp"), key_display="↑↓", priority=True),
        Binding("down", "tip(1)", tr("Tipp"), show=False, priority=True),
        Binding("pagedown", "detail(1)", tr("mehr"), key_display=tr("Bild↓"), priority=True),
        Binding("pageup", "detail(-1)", tr("mehr"), show=False, priority=True),
        Binding("left", "step(-1)", tr("zurück"), key_display="←", priority=True),
        Binding("right,space", "step(1)", tr("weiter"), key_display="→", priority=True),
        Binding("j", "year", tr("Jahr")),
        Binding("n", "mask", tr("Namen")),
        Binding("w", "reveal", tr("Werte")),
        Binding("d", "diff", tr("Diff")),
        Binding("b", "clean", tr("Bereinigen")),
        Binding("s", "write", tr("Schreiben")),
        Binding("r", "remix", "Remix"),
        Binding("e", "export", tr("Export")),
        Binding("q", "quit", tr("Ende")),
        *[Binding(key, f"answer({i})", show=False) for i, key in enumerate("abcd")],
    ]


def Histreel(*args, **kwargs):
    """Die App in der gewählten Sprache: Textual legt die Tastenbeschriftung je Klasse fest."""
    return type("Histreel", (_Histreel,), {"BINDINGS": bindings()})(*args, **kwargs)
