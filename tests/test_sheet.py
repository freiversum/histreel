"""Das Blatt der TUI-Story. Alle Daten hier sind erfunden."""
import pytest

from histreel import blockfont, i18n, sheet, story, tips
from histreel.svg import width
from histreel.merge import merge
from test_merge import history, machine

# 80×24 ist das kleinste Terminal: minus Kopfzeile und Fußleiste bleiben 80×22
SIZES = [(80, 22), (100, 28), (127, 30), (190, 50),
         (200, 22), (80, 50), (99, 40)]      # geteilte Fenster: breit und flach, schmal und hoch
LONG = "mein-sehr-langes-eigenes-werkzeug.sh"


def variants():
    a = history(48, ["ssh pi"] * 3 + ["apt update"] * 2 + ["git status", "yay"])
    a += history(30, ["ssh pi"] * 4 + ["apt update", "git status"], year=2025)
    one = merge([("a", machine("a", a))])
    others = history(9, ["apt update", "apt upgrade", "git pull", "cd x", "ssh a", "ls"])
    fleet = merge([(n, machine(n, a if n == "a" else others)) for n in "abcde"])
    packages = {"since": "2026-03-01", "installed": 12345, "upgraded": 45678, "removed": 9012}
    loud = dict(fleet, packages=packages, commands=123456, characters=98765432, classic=900, modern=30,
                top=[[LONG, 99999], [LONG + "2", 45000], ["b", 300], ["c", 20], ["d", 1]],
                follows=[[f"{LONG} → {LONG}", 9999]], record_day=["2026-11-30", 4567],
                archive={**fleet["archive"], "top": [[LONG, 99999], [LONG + "2", 5000], ["b", 30], ["c", 20], ["d", 10]]},
                git={"since": "2026-08-01", "commits": 7492, "with_agent": 7252, "repos": 40},
                flatpak={"since": "2026-09-01", "installed": 40, "updated": 233, "removed": 12, "runtimes": 9},
                boots={"since": "2026-09-01", "boots": 105, "longest_hours": 300},
                habits={"sy": 12345, "curlsh": 999, "chmod": 99, "ssh": 9999, "ssh_repeated": 3, "cd": 99999})
    thin = dict(one, packages=None, follows=[], commands=1, days=1, characters=10, calls=25,
                groups={k: 0 for k in one["groups"]})
    # nur Flatpak, Commits ohne Agent und ohne Repozahl, ein einziger Tipp
    other = dict(one, git={"since": "2026-01-01", "commits": 5, "with_agent": 0, "repos": None},
                 flatpak={"since": "2026-01-01", "installed": 1, "updated": 2, "removed": 0, "runtimes": 3},
                 boots=None, habits={"exit": 30})
    return {"eins": one, "flotte": fleet, "laut": loud, "mager": thin, "andere": other}


@pytest.mark.parametrize("lang", i18n.LANGUAGES)
def test_every_page_fits_without_overlap(lang):
    i18n.set_language(lang)
    bad, seen = {}, set()
    for name, facts in variants().items():
        pages = sheet.slides(facts)
        for w, h in SIZES:
            for page in pages:
                seen.add(page.name)
                for answer in (None, 0, 1) if page.name == "quiz" else (None,):
                    found = sheet.draw(page, facts, w, h, 1, len(pages), answer).problems
                    if found:
                        bad.setdefault((page.name, w, h), (name, found[:2]))
    assert not bad
    assert seen == {*sheet.PAGES, "quiz"}


def test_tiny_terminals_do_not_crash():
    facts = variants()["laut"]
    for w, h in ((60, 18), (30, 8), (1, 1), (0, 0)):
        for page in sheet.slides(facts):
            drawn = sheet.draw(page, facts, w, h)
            assert len(drawn.cells) == h and all(len(row) == w for row in drawn.cells)


@pytest.mark.parametrize("lang", i18n.LANGUAGES)
def test_blockfont_covers_every_big_word(lang):
    i18n.set_language(lang)
    words = [line for title, _ in story.types().values() for line in title]
    words += [i18n.clock(h) for h in range(24)] + [i18n.day(f"2026-{m:02}-28") for m in range(1, 13)]
    words += ["+" + i18n.percent(42), "±" + i18n.percent(0), "-" + i18n.percent(50), "1234567890"]
    words += [i18n.tr("{n} Tag.", n=1), i18n.tr("{n} Tage.", n=365), "Hist", "reel."]
    assert not [w for w in words if not blockfont.known(w)]
    assert all(len(rows) == 7 and len({len(r) for r in rows}) == 1 for rows in blockfont.FONT.values())


def test_calendar_is_a_full_rectangle():
    for year in (2023, 2026, 2028):
        cells = sheet.calendar_cells({"year": year, "per_day": {f"{year}-01-01": 1}})
        assert len(cells) % 7 == 0 and sum(used for *_, used in cells) == 1


@pytest.mark.parametrize("lang", i18n.LANGUAGES)
def test_every_tip_fits_the_sheet_and_the_export(lang):
    i18n.set_language(lang)
    base = variants()["eins"]
    keys = [*tips.HABITS, "ssh_repeated", "cd"]
    for key in keys:
        facts = dict(base, habits={key: 999, "ssh": 999})
        pages = sheet.slides(facts)
        page = next((p for p in pages if p.name == "tipps"), None)
        assert page, key
        for w, h in SIZES:
            assert not sheet.draw(page, facts, w, h, 1, len(pages)).problems, (key, w, h)
        big, head, rows = page.rows[0]
        assert width(head, 46) <= 872 - min(width(big, 130), 330) - 40, (key, head)
        assert all(width(row, 44) <= 872 for row in rows), (key, rows)
