"""Alle Daten hier sind erfunden."""
import asyncio
import datetime as dt

import pytest

pytest.importorskip("textual")

from textual.containers import VerticalScroll  # noqa: E402
from textual.widgets import ContentSwitcher  # noqa: E402

from histreel import tips
from histreel.clean import clean  # noqa: E402
from histreel.export import renderer  # noqa: E402
from histreel.sources import Event, Source  # noqa: E402
from histreel.tui import Histreel, quiz_options  # noqa: E402

NAMES = ["ssh", "pacman", "mein-sehr-langes-eigenes-werkzeug.sh", "git", "cat", "grep", "less", "vim", "ls", "cd"]


def sample():
    events, t = [], int(dt.datetime(2026, 1, 5, 8).timestamp())
    for i, name in enumerate(NAMES):
        for k in range(60 - i * 5):
            t += 4000
            events.append(Event(t, f"{name} x"))
    for k in range(6):     # ein Ritual
        t += 4000
        events += [Event(t, "make x"), Event(t + 30, "rsync x")]
    events.append(Event(int(dt.datetime(2025, 5, 1, 12).timestamp()), "ls"))
    events += [Event(None, "altes-ding.sh")] * 30
    return clean([Source("bash", "/home/x/.bash_history", events)])


def app(tmp_path):
    packages = {"since": "2026-03-01", "installed": 1234, "upgraded": 45678, "removed": 90}
    return Histreel(sample(), 2026, lambda y: {"packages": packages}, outdir=str(tmp_path))


def drive(tmp_path, steps, size=(80, 24)):
    async def run():
        a = app(tmp_path)
        async with a.run_test(size=size) as pilot:
            await steps(a, pilot)

    asyncio.run(run())


def shown(a):
    """Was gerade auf dem Schirm steht."""
    blatt = a.query_one("#blatt")
    return "\n".join(blatt.render_line(y).text for y in range(blatt.size.height))


def test_every_slide_fits_80x24(tmp_path):
    async def steps(a, pilot):
        total = len(a.slides())
        assert total == 11     # zehn Seiten und das Quiz
        for i in range(total):
            await pilot.pause()
            blatt = a.query_one("#blatt")
            assert shown(a) and tuple(blatt.size) == (80, 22)
            assert not blatt.sheet.problems, (a.slides()[i].name, blatt.sheet.problems[:3])
            assert f"{i + 1:02d}/{total:02d}" in shown(a)
            await pilot.press("right")

    drive(tmp_path, steps)


def test_screen_follows_names_and_year(tmp_path):
    async def steps(a, pilot):
        await pilot.press("right", "right", "right")
        await pilot.pause()
        assert "eigenes-werkzeug" in shown(a)
        await pilot.press("n")
        await pilot.pause()
        assert "eigenes-werkzeug" not in shown(a) and "eigenes Werkzeug 1" in shown(a)
        await pilot.press("j")
        await pilot.pause()
        assert "2025" in shown(a) and "01/" in shown(a)

    drive(tmp_path, steps)


def test_quiz(tmp_path):
    async def steps(a, pilot):
        await pilot.press("right", "right")
        assert a.slides()[a.page].name == "quiz"
        options = quiz_options(a.facts())
        assert ["ssh", 60] in options and len(options) == 4
        await pilot.press("a")
        assert a.answer == 0
        await pilot.press("b")
        assert a.answer == 0      # eine Antwort bleibt
        await pilot.press("right")
        assert a.slides()[a.page].name == "top"

    drive(tmp_path, steps)


def test_paging_stops_at_the_ends(tmp_path):
    async def steps(a, pilot):
        await pilot.press("left")
        assert a.page == 0
        await pilot.press(*["right"] * 30)
        assert a.page == len(a.slides()) - 1

    drive(tmp_path, steps)


def test_views_year_and_mask(tmp_path):
    async def steps(a, pilot):
        await pilot.press("2")
        assert a.query_one(ContentSwitcher).current == "pult"
        await pilot.press("right")
        assert a.page == 0        # Blättern gehört zur Story
        await pilot.press("3")
        assert a.query_one(ContentSwitcher).current == "quellen"
        await pilot.press("j")
        assert a.year == 2025
        await pilot.press("j", "n")
        assert a.year == 2026 and a.masked
        assert "eigenes Werkzeug 1" in dict(a.facts()["top"])

    drive(tmp_path, steps)


def test_export_from_tui_is_always_masked(tmp_path):
    async def steps(a, pilot):
        await pilot.press("e")
        await a.workers.wait_for_complete()
        assert not a.masked
        files = list((tmp_path / "histreel-2026").iterdir())
        if renderer():
            assert sum(p.suffix == ".png" for p in files) == sum(p.suffix == ".svg" for p in files)
        written = "".join(p.read_text() for p in files if p.suffix != ".png")
        assert "langes-eigenes" not in written and "altes-ding" not in written

    drive(tmp_path, steps)


def test_board_has_one_or_two_columns(tmp_path):
    for size, wide in (((80, 24), False), ((140, 40), True)):
        async def steps(a, pilot):
            await pilot.press("2")
            assert a.query_one("#raster").has_class("breit") is wide
            assert a.query_one("#pult", VerticalScroll).max_scroll_x == 0

        drive(tmp_path, steps, size)


def test_tips_view_shows_private_findings_but_never_exports_them(tmp_path):
    secret = [Source("bash", "/home/x/.bash_history", [Event(None, "qpdf --password=Sommer2026 a b")])]
    found = tips.private_tips(secret, str(tmp_path))

    async def run():
        example = tips.Tip("tldr", "comfort", "tldr", "1", sections=[("tar", ["$ tar --nur-tui"])])
        a = Histreel(sample(), 2026, lambda y: {}, outdir=str(tmp_path), private=found, examples=[example])
        async with a.run_test(size=(80, 24)) as pilot:
            await pilot.press("4")
            await pilot.pause()
            assert a.current_view() == "tipps" and [t.key for t in a.tips()][0] == "geheim"
            assert a.query_one("#tippbox").border_title == found[0].title
            await pilot.press("down", "down", "down", "down", "down")
            assert a.tip == len(a.tips()) - 1
            await pilot.press("up", "up", "up", "up", "up")
            assert a.tip == 0
            await pilot.press("e")
            await a.workers.wait_for_complete()

    asyncio.run(run())
    written = "".join(p.read_text(errors="replace") for p in tmp_path.rglob("*.svg"))
    assert written and "Sommer2026" not in written and "password" not in written and "nur-tui" not in written


def test_arrows_still_scroll_the_board(tmp_path):
    async def steps(a, pilot):
        await pilot.press("2")
        await pilot.pause()
        await pilot.press("down", "down", "down")
        await pilot.pause()
        assert a.query_one("#pult").scroll_y > 0

    drive(tmp_path, steps)


def test_r_cycles_the_sayings_and_export_keeps_them(tmp_path):
    async def steps(a, pilot):
        first = a.slides()[0].text
        await pilot.press("r")
        second = a.slides()[0].text
        assert second != first and a.facts()["remix"] == {"cover": 1}
        await pilot.press("r", "r")
        assert a.slides()[0].text == first
        await pilot.press("r", "e")
        await a.workers.wait_for_complete()
        written = "".join(p.read_text() for p in tmp_path.rglob("01-*.svg"))
        assert written

    drive(tmp_path, steps)
