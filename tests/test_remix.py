import pytest

from histreel import i18n, remix, sheet, story
from histreel.svg import width
from test_sheet import SIZES, variants

# Schriftgröße der Zeilen auf der Exportseite
TITLE = {"top": 100, "commits": 100, "maschine": 100}
TEXT = {"cover": 56, "zahlen": 52, "uhr": 40, "typ": 52, "ritual": 52, "jahrgang": 50, "archiv": 48,
        "gedaechtnis": 46, "vorjahr": 52, "bon": 30}
MORE = {"uhr": 44, "ritual": 44, "jahrgang": 50}


@pytest.mark.parametrize("lang", i18n.LANGUAGES)
@pytest.mark.parametrize("pick", [1, 2])
def test_every_remix_fits_tui_and_export(lang, pick):
    i18n.set_language(lang)
    seen = set()
    for kind, base in variants().items():
        facts = dict(base, remix=dict.fromkeys(remix.PAGES, pick))
        before = {p.name: p for p in story.build(base)}
        pages = sheet.slides(facts)
        for page in pages:
            if page.name not in remix.PAGES:
                continue
            seen.add(page.name)
            old = before[page.name]
            assert (page.title, page.text, page.more) != (old.title, old.text, old.more), (kind, page.name)
            assert page.big == old.big and page.rows == old.rows
            for field, sizes in (("title", TITLE), ("text", TEXT), ("more", MORE)):
                lines = getattr(page, field)
                if page.name in sizes and (field != "more" or lines):
                    assert len(lines) == len(getattr(old, field)), (kind, page.name, field)
                    for line in lines:
                        assert width(line, sizes[page.name]) <= 872, (kind, page.name, line)
            for w, h in SIZES:
                assert not sheet.draw(page, facts, w, h, 1, len(pages)).problems, (kind, page.name, w, h)
    assert len(seen) >= 9, seen


def test_every_group_has_two_more_jokes():
    for group in [*story.types()]:
        page = story.Page("typ", "", text=["x"], data={"group": group, "n": 3})
        assert len(remix._typ(page, page.data, {})) == 2
