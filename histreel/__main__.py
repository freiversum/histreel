"""Kommandozeile: histreel [tui] | sources | facts | merge | export | check"""
import argparse
import datetime as dt
import json
import os
import sys

from . import __version__, claude, i18n, repair, system
from .clean import clean
from .export import export, renderer
from .facts import SCHEMA, build, collect, derive
from .i18n import tr
from .merge import MergeError, merge
from .privacy import anonymize
from .sources import load
from .tips import BETTER, example_tips, habits, is_tumbleweed, private_tips, zoxide_ready
from .check import inspect, pace, shells, undated_help


def parser():
    p = argparse.ArgumentParser(prog="histreel", description=tr("History-Rückblick fürs Terminal. Alles bleibt lokal."))
    p.add_argument("--version", action="version", version=f"histreel {__version__}")
    p.add_argument("--lang", choices=i18n.LANGUAGES, help=tr("Sprache (Vorgabe: aus LANG)"))
    p.add_argument("--pacman-log", help=tr("Vorgabe: {path}, nur für das eigene Home", path=system.PACMAN_LOG))
    p.add_argument("--home", default=os.path.expanduser("~"), help=tr("Home-Verzeichnis, dessen History gelesen wird"))
    sub = p.add_subparsers(dest="command")
    t = sub.add_parser("tui", help=tr("Oberfläche im Terminal (Vorgabe, braucht Textual)"))
    t.add_argument("--year", type=int, help=tr("Jahr (Vorgabe: das jüngste mit Daten)"))
    sub.add_parser("sources", help=tr("zeigen, welche Dateien was beitragen"))
    f = sub.add_parser("facts", help=tr("Fakten als JSON ausgeben"))
    f.add_argument("--year", type=int, help=tr("Jahr (Vorgabe: das jüngste mit Daten)"))
    f.add_argument("-o", "--output", help=tr("in Datei statt auf die Ausgabe"))
    e = sub.add_parser("export", help=tr("Seiten als SVG, PNG und HTML-Story schreiben"))
    e.add_argument("--year", type=int, help=tr("Jahr (Vorgabe: das jüngste mit Daten)"))
    e.add_argument("-o", "--output", help=tr("Zielordner (Vorgabe: histreel-JAHR)"))
    e.add_argument("--no-png", action="store_true", help=tr("ohne PNG (sonst immer, wenn resvg oder rsvg-convert da ist)"))
    e.add_argument("--facts", metavar="FILE", help=tr("aus einer Faktendatei statt aus der History"))
    e.add_argument("--names", action="store_true", help=tr("eigene Programmnamen und Rechnername zeigen"))
    m = sub.add_parser("merge", help=tr("Faktendateien mehrerer Rechner zusammenführen (privat)"))
    m.add_argument("files", nargs="+", metavar="FILE")
    m.add_argument("-o", "--output", required=True, help=tr("in Datei statt auf die Ausgabe"))
    u = sub.add_parser("muster", help=tr("nur anonyme Zählwerte je Tipp-Regel ausgeben, zum Weitergeben"))
    u.add_argument("--year", type=int, help=tr("Jahr (Vorgabe: das jüngste mit Daten)"))
    u.add_argument("-o", "--output", help=tr("in Datei statt auf die Ausgabe"))
    sub.add_parser("check", help=tr("History-Einstellungen prüfen und Änderungen als Diff zeigen"))
    return p


def run_muster(cleaned, year, output):
    """Anonyme Zählwerte: je Regel, wie oft sie in diesem Jahr zutraf. Keine Befehle, Namen, Pfade oder Rechner."""
    commands = [c for ts, c in cleaned.timed if dt.datetime.fromtimestamp(ts).year == year]
    rules = habits(commands, zoxide=True, tumbleweed=True, tools=list(BETTER))
    return write_json({"histreel": __version__, "year": year, "commands": len(commands), "rules": dict(sorted(rules.items()))}, output)


def collectors(home, own, source):
    """Funktionen Jahr -> Zahlen: System (schnell) und git (dauert). Systemlogs nur für das eigene Home."""
    setup = {"zoxide": zoxide_ready(home), "tumbleweed": own and is_tumbleweed()}

    def system_numbers(year):
        started, apps = system.journal(year) if own else (None, None)
        if not source:
            return {"packages": None, "boots": started, "flatpak": apps, **setup}
        name, path, reader = source
        found = reader(path, year)
        if found:
            found["source"] = name
        return {"packages": found, "boots": started, "flatpak": apps, **setup}

    return system_numbers, lambda year, ids=False: system.git(home, year, ids)


def show_check(home, cleaned):
    results = inspect(home, shells(cleaned, home), pace(cleaned), cleaned.dated())
    if not results:
        print(tr("Keine bash- oder zsh-Befehle gefunden. fish behält von sich aus alles."))
    for rc, findings, diff in results:
        print(f"~/{rc}")
        for ok, sentence in findings:
            print(f"  {'✓' if ok else '✘'} {sentence}")
        if diff:
            print("\n" + tr("Vorschlag, histreel ändert selbst nichts:") + f"\n\n{diff}")
    print("\n" + tr("Eingebundene Dateien und /etc bleiben unberücksichtigt."))
    return 0


def nothing_dated(year, cleaned=None, home=None):
    """Grund und Abhilfe, wenn es für das Jahr keine datierten Befehle gibt."""
    print(tr("Für {year} gibt es keine datierten Befehle. 'histreel sources' zeigt, warum.", year=year), file=sys.stderr)
    for line in undated_help(cleaned, home) if cleaned and not cleaned.timed else []:
        print("\n" + line, file=sys.stderr)


def show_private(private):
    """Sicherheitsfunde ohne Oberfläche, die Werte immer verdeckt. Sie brauchen kein Datum."""
    for tip in private:
        print(f"\n{tip.title} ({tip.count})")
        for base, hidden, _, n, _ in tip.items:
            print(f"  {base}: {hidden}" + (f" ({n}×)" if n > 1 else ""))
        for name, _ in tip.found:
            print(f"  {name}")
        for line in tip.now:
            print(f"  → {line}")


def tui(cleaned, year, home, own, source, private, examples, env=None):
    try:
        from .tui import Histreel
    except ModuleNotFoundError as error:
        if error.name not in ("textual", "rich"):
            raise
        print(tr("Die Oberfläche braucht Textual (Arch: python-textual, sonst: pip install textual).") + "\n"
              + tr("Ohne geht: histreel export"), file=sys.stderr)
        return 1
    if not any(dt.datetime.fromtimestamp(ts).year == year for ts, _ in cleaned.timed):
        nothing_dated(year, cleaned, home)
        if not cleaned.timed:
            show_private(private)
        return 1
    system_numbers, git_numbers = collectors(home, own, source)
    unreadable = source[0] if source and not os.access(source[1], os.R_OK) else None
    edit = {}
    if own:         # Bereinigen und Schreiben nur im eigenen Home, die Dateien lädt es bei jedem Aufruf neu
        edit = {"jobs": lambda: repair.plan(load(home, env), env),
                "rescan": lambda: private_tips(load(home, env), home, env)}
    Histreel(cleaned, year, system_numbers, git_numbers, home=home, unreadable=unreadable, private=private, examples=examples, **edit).run()
    return 0


def write_json(data, output):
    text = json.dumps(data, ensure_ascii=False, indent=1)
    if not output:
        print(text)
        return 0
    # nur für den eigenen Benutzer lesbar
    descriptor = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(descriptor, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    return 0


def read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as error:
        raise MergeError(f"{path}: {error}") from error


def run_merge(files, output):
    try:
        data = merge([(path, read_json(path)) for path in files])
    except MergeError as error:
        print(error, file=sys.stderr)
        return 1
    write_json(data, output)
    print(tr("{n} Rechner in {out} zusammengeführt. Die Datei ist privat.", n=len(data["merge"]["machines"]), out=output))
    return 0


def export_file(a):
    """Export aus einer Faktendatei, ohne eigene History, Logs und git."""
    try:
        data = read_json(a.facts)
        if not isinstance(data, dict) or data.get("schema") != SCHEMA or "merge" not in data:
            raise MergeError(tr("{file}: keine Faktendatei von diesem Histreel (histreel facts -o).", file=a.facts))
    except MergeError as error:
        print(error, file=sys.stderr)
        return 1
    facts = derive(data["merge"])
    hosts = [m["host"] for m in data["merge"]["machines"]]
    return write_export(facts, a, hosts[0] if len(hosts) == 1 else None)


def write_export(facts, a, hostname, cleaned=None):
    if not facts["commands"]:
        nothing_dated(facts["year"], cleaned, a.home)
        return 1
    png = not a.no_png and renderer() is not None
    host = hostname if a.names else None
    out = a.output or f"histreel-{facts['year']}"
    written = export(facts if a.names else anonymize(facts), out, host, png)
    print(tr("{n} Dateien in {out}. Start: {start}", n=len(written), out=out, start=os.path.join(out, "story.html")))
    if not a.names:
        print(tr("Eigene Namen sind ersetzt; --names zeigt sie."))
    if not png and not a.no_png:
        print(tr("Ohne PNG: dafür fehlt resvg oder rsvg-convert."), file=sys.stderr)
    return 0


def language(argv):
    """--lang vorab lesen, damit auch die Hilfe in der gewählten Sprache erscheint."""
    early = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    early.add_argument("--lang")
    return early.parse_known_args(argv)[0].lang or i18n.detect()


def main(argv=None):
    i18n.set_language(language(argv))
    a = parser().parse_args(argv)
    own = os.path.realpath(a.home) == os.path.realpath(os.path.expanduser("~"))
    env = os.environ if own else {}
    if a.command == "merge":
        return run_merge(a.files, a.output)
    if a.command == "export" and a.facts:
        return export_file(a)
    sources = load(a.home, env)
    if not sources:
        print(tr("Keine History unter {home} gefunden.", home=a.home), file=sys.stderr)
        return 1
    dated = [e.ts for s in sources for e in s.events if e.ts]
    cache = claude.cache_path(env) if own else None
    if dated and cache and not os.path.exists(cache) and os.path.isdir(claude.root(a.home, env)):
        print(tr("Durchsuche die Claude-Transkripte, beim ersten Mal dauert das etwas …"), file=sys.stderr)
    cleaned = clean(sources, claude.runs(a.home, env, min(dated), cache) if dated else None)

    if a.command == "sources":
        print(f"{tr('Datei'):<34}{tr('Einträge'):>9}{tr('datiert'):>9}{tr('Maschine'):>10}{'Claude':>8}{tr('Import'):>8}{tr('ohne Zeit'):>11}")
        for s in cleaned.stats:
            name = os.path.relpath(s["path"], a.home)
            print(f"{name[-33:]:<34}{s['entries']:>9}{s['timed']:>9}{s['machine']:>10}{s['claude']:>8}{s['burst']:>8}{s['undated']:>11}"
                  + ("  " + tr("Fehler: {error}", error=s["error"]) if s["error"] else ""))
        print("\n" + tr("Nach Abzug von Kopien datiert: {n}", n=len(cleaned.timed)))
        for line in undated_help(cleaned, a.home):
            print("\n" + line)
        return 0

    year = getattr(a, "year", None) or (dt.datetime.fromtimestamp(cleaned.timed[-1][0]).year if cleaned.timed else dt.date.today().year)
    source = ("pacman.log", a.pacman_log, system.pacman) if a.pacman_log else (system.package_log() if own else None)
    if a.command in (None, "tui"):
        return tui(cleaned, year, a.home, own, source, private_tips(sources, a.home, env), example_tips(cleaned, year), env)
    if a.command == "check":
        return show_check(a.home, cleaned)
    if a.command == "muster":
        return run_muster(cleaned, year, a.output)
    system_numbers, git_numbers = collectors(a.home, own, source)
    if a.command == "facts":
        full = collect(cleaned, year, git=git_numbers(year, ids=True), host=os.uname().nodename, **system_numbers(year))
        return write_json({**derive(full), "merge": full}, a.output)
    facts = build(cleaned, year, git=git_numbers(year), **system_numbers(year))
    return write_export(facts, a, os.uname().nodename, cleaned)


if __name__ == "__main__":
    sys.exit(main())
