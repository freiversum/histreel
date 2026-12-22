"""Deutsch und Englisch. Alle Daten sind erfunden."""
import ast
import asyncio
import datetime as dt
import pathlib
import re

import pytest

import histreel
from histreel import i18n
from histreel.check import check
from histreel.clean import clean
from histreel.export import export
from histreel.facts import build
from histreel.i18n_en import EN
from histreel.pages import build as pages, card
from histreel.privacy import anonymize
from histreel.sources import Event, Source

ROOT = pathlib.Path(histreel.__file__).parent
GERMAN = re.compile(r"[äöüÄÖÜß]|\b(und|der|die|das|Befehle?|Tage?|du|dein|Dein|mal|mit|nichts)\b")


def cleaned():
    t, events = int(dt.datetime(2026, 3, 1, 8).timestamp()), []
    for i, name in enumerate(["ssh", "pacman", "mein-werkzeug.sh", "git", "cat", "grep", "less", "vim", "ls", "cd"]):
        for _ in range(40 - i * 3):
            t += 5000
            events.append(Event(t, f"{name} x"))
    for _ in range(6):
        t += 5000
        events += [Event(t, "make x"), Event(t + 30, "rsync x")]
    events += [Event(None, "altes-ding.sh")] * 30
    return clean([Source("bash", "/x/.bash_history", events)])


def facts():
    found = build(cleaned(), 2026, git={"since": "2026-05-01", "commits": 5, "with_agent": 2, "repos": 1},
                 boots={"since": "2026-05-01", "boots": 3, "longest_hours": 9},
                 flatpak={"since": "2026-05-01", "installed": 1, "updated": 2, "removed": 0, "runtimes": 1},
                 packages={"since": "2026-05-01", "installed": 7, "upgraded": 8, "removed": 9})
    # alle drei Sorten Tipps, damit auch deren Sätze geprüft werden
    return {**found, "habits": {"sy": 3, "ssh": 9, "ssh_repeated": 1, "cd": 40}}


def labels(svg):
    return re.findall(r'aria-label="([^"]*)"', svg)


def literals():
    """Alle deutschen Sätze, die der Code an tr() oder plural() gibt."""
    for path in ROOT.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("tr", "plural"):
                first = node.args[0] if node.func.id == "tr" else None
                for arg in [first] if first is not None else node.args[1:]:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        yield arg.value


def test_every_sentence_has_a_translation():
    missing = sorted({s for s in literals() if s not in EN})
    assert not missing


def test_english_keeps_placeholders_and_has_no_em_dash():
    for german, english in EN.items():
        wanted = set(re.findall(r"\{(\w+)\}", german))
        assert set(re.findall(r"\{(\w+)\}", english)) <= wanted, german
        assert "—" not in english, german


def test_detect():
    assert i18n.detect({"LANG": "de_AT.UTF-8"}) == "de"
    assert i18n.detect({"LANG": "en_US.UTF-8"}) == "en"
    assert i18n.detect({"LC_ALL": "C", "LANG": "de_DE.UTF-8"}) == "en"


@pytest.mark.parametrize("lang", i18n.LANGUAGES)
def test_every_glyph_exists(lang, monkeypatch):
    from histreel import svg

    i18n.set_language(lang)
    missing = []
    original = svg.text

    def watched(x, y, s, size, fill=svg.INK, face="black", *args, **kwargs):
        missing.extend(c for c in str(s) if c != " " and c not in svg._faces()[face]["glyphs"])
        return original(x, y, s, size, fill, face, *args, **kwargs)

    monkeypatch.setattr("histreel.pages.text", watched)
    f = facts()
    pages(f, "host")
    pages(anonymize(f))
    card(f, "host")
    assert not missing


def test_english_export_has_no_german(tmp_path):
    i18n.set_language("en")
    export(anonymize(facts()), tmp_path)
    names = sorted(p.name for p in tmp_path.iterdir())
    assert "02-numbers.svg" in names and "card.svg" in names and "13-receipt.svg" in names
    for path in tmp_path.glob("*.svg"):
        for label in labels(path.read_text()):
            assert not GERMAN.search(label), (path.name, label)
    html = (tmp_path / "story.html").read_text()
    assert '<html lang="en">' in html and ">all pages<" in html and "zurück" not in html


def test_switching_language_removes_the_other_files(tmp_path):
    export(facts(), tmp_path)            # deutsch, mit echten Namen
    i18n.set_language("en")
    export(anonymize(facts()), tmp_path)
    assert not [p.name for p in tmp_path.iterdir() if p.name.startswith("karte") or "zahlen" in p.name]


def test_english_history_check():
    i18n.set_language("en")
    findings, diff = check("bash", "HISTSIZE=1000\n", 24)
    assert not any(GERMAN.search(s) for _, s in findings)
    assert "# keep history (histreel check)" in diff


def test_english_tui_fits_80x24(tmp_path):
    pytest.importorskip("textual")
    from histreel.tui import Histreel

    i18n.set_language("en")
    (tmp_path / ".bashrc").write_text("HISTSIZE=1000\n")

    async def run():
        app = Histreel(cleaned(), 2026, lambda y: {"packages": facts()["packages"]}, home=str(tmp_path))
        async with app.run_test(size=(80, 24)) as pilot:
            await app.workers.wait_for_complete()
            descriptions = {b.binding.description for b in app.active_bindings.values()}
            assert {"next", "Quit", "Names"} <= descriptions and "weiter" not in descriptions
            for i in range(len(app.slides())):
                app.page = i
                app.show_slide()
                await pilot.pause()
                blatt = app.query_one("#blatt")
                blatt.render_line(0)
                assert not blatt.sheet.problems, app.slides()[i].name
                text = "\n".join(blatt.sheet.strings)     # samt der Wörter in Blockschrift
                if app.slides()[i].name != "archiv":
                    assert not GERMAN.search(text), (app.slides()[i].name, text)
            for view in ("2", "3"):      # Pult und Quellen, samt Diff
                await pilot.press(view, "d")
                await pilot.pause()
            from rich.console import Console

            for panel in app.query(".p"):
                if not panel.display or not hasattr(panel, "update"):
                    continue
                console = Console(width=120, record=True, file=open(tmp_path / "aus", "w"))
                console.print(panel.border_title or "")
                # Textual 2.1 (Debian trixie) nennt es renderable
                console.print(getattr(panel, "content", None) or panel.renderable)
                shown = console.export_text().replace(str(tmp_path), "")
                # Programmnamen und Zeilen aus der History sind keine Texte von uns
                shown = shown.replace("mein-werkzeug.sh", "").replace("altes-ding.sh", "")
                assert not GERMAN.search(shown), (panel.id, GERMAN.search(shown)[0], shown)

    asyncio.run(run())
