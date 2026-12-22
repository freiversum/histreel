"""Alle Daten hier sind erfunden."""
import datetime as dt
import shutil
import xml.dom.minidom

import pytest

from histreel import pages
from histreel.__main__ import main
from histreel.clean import clean
from histreel.export import export
from histreel.facts import build
from histreel.privacy import anonymize, is_public
from histreel.sources import Event, Source
from histreel.system import pacman

T = int(dt.datetime(2026, 3, 2, 10, 0).timestamp())


def facts(commands, archive=(), packages=None):
    events = [Event(T + i * 90, c) for i, c in enumerate(commands)] + [Event(None, c) for c in archive]
    return build(clean([Source("bash", "/x", events)]), 2026, which=lambda n: True, packages=packages)


def rich():
    return facts(["mein-geheimprojekt deploy", "ssh host"] * 15 + ["cat x", "grep y"] * 12,
                 archive=["altes-ding.sh"], packages={"since": "2026-03-01", "installed": 5, "upgraded": 9, "removed": 1})


def nobody(name):
    return None


def test_every_page_is_valid_svg():
    f = rich()
    f["archive"]["top"] = [["altes-ding.sh", 99], ["ls", 40]]
    slides = pages.build(f, "rechner")
    assert [n for n, _ in slides] == ["cover", "zahlen", "top", "uhr", "typ", "ritual", "jahrgang", "archiv",
                                      "gedaechtnis", "bon"]
    for _, svg in slides + [("karte", pages.card(f, "rechner"))]:
        xml.dom.minidom.parseString(svg)


def test_pages_without_findings_are_left_out_and_renumbered():
    slides = pages.build(facts(["ls"]))
    assert [n for n, _ in slides] == ["cover", "zahlen", "uhr", "gedaechtnis", "bon"]
    assert 'aria-label="05/05"' in slides[-1][1]


def test_type_and_vintage():
    f = rich()
    assert pages.archetype(f) == ("remote", 15)
    assert pages.vintage(f) == (1991, 100)
    assert pages.vintage(facts(["cat a"])) is None
    spread = facts(["a1", "a2", "a3", "a4", "a5", "a6", "a7", "ssh"] * 3)
    assert pages.archetype(spread) == (None, 0)


def test_is_public():
    assert is_public("ssh", nobody)
    assert is_public("inkscape", lambda n: "/usr/bin/inkscape")
    assert not is_public("lui-deploy", lambda n: "/home/x/.local/bin/lui-deploy")
    assert not is_public("lui-deploy", lambda n: "/usr/local/bin/lui-deploy")
    assert not is_public("abrufen.sh", lambda n: "/usr/bin/abrufen.sh")
    assert not is_public("verschwunden", nobody)


def test_export_hides_own_names_and_removes_old_files(tmp_path):
    f = rich()
    export(f, tmp_path, "rechner")
    assert "mein-geheimprojekt" in (tmp_path / "story.html").read_text()
    (tmp_path / "notiz.svg").write_text("meins")
    export(anonymize(f, nobody), tmp_path)
    everything = "".join(p.read_text() for p in tmp_path.iterdir())
    assert "geheimprojekt" not in everything and "altes-ding" not in everything and "rechner" not in everything
    assert "eigenes Werkzeug 1" in everything
    assert (tmp_path / "notiz.svg").exists()


def test_same_name_keeps_same_alias():
    a = anonymize(rich(), nobody)
    top = dict(a["top"])
    assert "eigenes Werkzeug 1" in top
    assert all("geheim" not in pair for pair, _ in a["follows"])


def test_story_has_no_outside_references(tmp_path):
    export(rich(), tmp_path)
    html = (tmp_path / "story.html").read_text()
    assert "default-src 'none'" in html
    assert "http" not in html.replace("http://www.w3.org/2000/svg", "").replace('http-equiv', "")


@pytest.mark.skipif(not (shutil.which("resvg") or shutil.which("rsvg-convert")), reason="kein SVG-Renderer")
def test_png(tmp_path):
    written = export(facts(["ls"]), tmp_path, png=True)
    assert sum(p.endswith(".png") for p in written) == sum(p.endswith(".svg") for p in written) == 6


def test_pacman_log(tmp_path):
    log = tmp_path / "pacman.log"
    log.write_text("[2025-12-31T10:00:00+0100] [ALPM] installed a (1)\n"
                   "[2026-02-01T10:00:00+0100] [ALPM] installed b (1)\n"
                   "[2026-02-02T10:00:00+0100] [ALPM] upgraded b (1 -> 2)\n"
                   "[2026-02-02T10:00:00+0100] [PACMAN] starting full system upgrade\n")
    assert pacman(log, 2026) == {"since": "2026-02-01", "installed": 1, "upgraded": 1, "removed": 0}
    assert pacman(log, 2024) is None
    assert pacman(tmp_path / "fehlt", 2026) is None


def test_cli_export(tmp_path):
    (tmp_path / ".bash_history").write_text(f"#{T}\nls\n")
    assert main(["--home", str(tmp_path), "export", "-o", str(tmp_path / "out")]) == 0
    assert (tmp_path / "out" / "story.html").exists()
    assert main(["--home", str(tmp_path), "export", "--year", "2001", "-o", str(tmp_path / "o2")]) == 1
    assert not (tmp_path / "o2").exists()
