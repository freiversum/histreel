"""Vergleich und mehrere Rechner. Alle Daten sind erfunden."""
import datetime as dt
import json
import os
import re

import pytest

from histreel import i18n
from histreel.__main__ import main
from histreel.clean import clean
from histreel.facts import collect, derive
from histreel.merge import MergeError, merge
from histreel.pages import build as pages
from histreel.privacy import anonymize
from histreel.sources import Event, Source


def history(days, lines, year=2026, month=3):
    start = dt.datetime(year, month, 1, 9)
    return [Event(int((start + dt.timedelta(d, minutes=i * 20)).timestamp()), line)
            for d in range(days) for i, line in enumerate(lines)]


def machine(host, events, installed=("apt",), git=None, **more):
    """installed: was dieser Rechner unter /usr/bin findet."""
    which = lambda n: f"/usr/bin/{n}" if n in installed else None
    cleaned = clean([Source("bash", "/x/.bash_history", events)])
    full = collect(cleaned, 2026, which, host=host, git=git, **more)
    return {**derive(full), "merge": full}


def gitdata(since, **ids):
    return {"since": since, "ids": ids, "repos": 1}


ALPHA = history(25, ["ssh pi", "apt update", "eigenes.sh"]) + history(21, ["ssh pi"], year=2025)
BETA = history(12, ["apt update", "apt upgrade", "git status"])


def merged():
    return merge([("a", machine("alpha-host", ALPHA, git=gitdata("2026-03-02", aa=1, bb=0))),
                  ("b", machine("beta-host", BETA, git=gitdata("2026-02-01", bb=0, cc=1)))])


def test_counts_add_up_days_and_commits_only_once():
    f = merged()
    assert f["commands"] == 25 * 3 + 12 * 3
    assert f["days"] == 25                                   # beide ab dem 1.3.
    assert dict(f["top"])["apt"] == 25 + 24
    assert f["record_day"][1] == 6
    assert f["git"] == {"since": "2026-02-01", "commits": 3, "with_agent": 2, "repos": None}
    assert [m["host"] for m in f["machines"]] == ["alpha-host", "beta-host"]


def test_full_counts_keep_names_beyond_the_top_list():
    many = [f"werkzeug{i:02d}" for i in range(20)]
    a = machine("a", history(3, many), installed=many)
    b = machine("b", history(3, many[-1:] * 5), installed=many)
    assert len(a["top"]) == 12 and len(a["merge"]["counts"]) == 20
    assert merge([("a", a), ("b", b)])["top"][0] == [many[-1], 18]


def test_rare_unknown_words_stay_out_of_the_file():
    data = machine("a", history(1, ["ls", "hunter2geheim"]))
    assert "hunter2geheim" not in json.dumps(data) and data["programs"] == 2


@pytest.mark.parametrize("files, message", [
    ([("a", {"schema": 1})], "keine Faktendatei"),
    ([("a", machine("x", BETA)), ("b", machine("x", BETA))], "Rechner doppelt"),
])
def test_refusals(files, message):
    with pytest.raises(MergeError, match=message):
        merge(files)


def test_refuses_different_years():
    a = machine("a", BETA)
    b = machine("b", BETA)
    b["merge"]["year"] = 2025
    with pytest.raises(MergeError, match="verschiedene Jahre"):
        merge([("a", a), ("b", b)])


def test_previous_year_needs_twenty_days():
    events = history(25, ["ls"])
    assert machine("a", events + history(19, ["ls"], year=2025))["previous"] is None
    old = machine("a", events + history(20, ["ls", "ls"], year=2025))["previous"]
    assert old["days"] == 20 and old["rows"] == [["ls", 40, 25]]
    # zwei Rechner kommen zusammen auf genug Tage
    halves = [machine(h, events + history(12, ["ls"], year=2025, month=m)) for h, m in (("a", 1), ("b", 2))]
    assert [h["previous"] for h in halves] == [None, None]
    assert merge(list(zip("ab", halves)))["previous"]["days"] == 24


def test_single_machine_has_no_fleet_page():
    names = [n for n, _ in pages(machine("a", BETA))]
    assert "rechner" not in names and "vorjahr" not in names


@pytest.mark.parametrize("lang", i18n.LANGUAGES)
def test_new_pages_and_no_private_names_when_shared(lang, monkeypatch):
    from histreel import svg

    i18n.set_language(lang)
    original, missing = svg.text, []

    def watched(x, y, s, size, fill=svg.INK, face="black", *args, **kwargs):
        missing.extend(c for c in str(s) if c != " " and c not in svg._faces()[face]["glyphs"])
        return original(x, y, s, size, fill, face, *args, **kwargs)

    monkeypatch.setattr("histreel.pages.text", watched)
    built = dict(pages(anonymize(merged())))
    assert {"vorjahr", "rechner"} <= set(built) and not missing
    everything = "".join(re.findall(r'aria-label="([^"]*)"', "".join(built.values())))
    assert "alpha-host" not in everything and "eigenes.sh" not in everything
    # apt ist auf beiden Quellrechnern bekannt, auch wenn dieser Rechner es nicht hat
    assert "apt" in everything


def test_command_line(tmp_path, capsys):
    paths = []
    for host, events in (("alpha-host", ALPHA), ("beta-host", BETA)):
        paths.append(str(tmp_path / f"{host}.json"))
        with open(paths[-1], "w") as fh:
            json.dump(machine(host, events), fh)
    target = str(tmp_path / "z.json")
    open(target, "w").close()
    os.chmod(target, 0o644)
    assert main(["merge", *paths, "-o", target]) == 0
    assert os.stat(target).st_mode & 0o777 == 0o600
    out = tmp_path / "out"
    assert main(["export", "--facts", target, "-o", str(out), "--no-png"]) == 0
    written = "".join(p.read_text() for p in out.iterdir())
    assert "alpha-host" not in written and any("rechner" in p.name for p in out.iterdir())
    assert main(["export", "--facts", str(tmp_path / "fehlt"), "-o", str(out)]) == 1


@pytest.mark.parametrize("lang", i18n.LANGUAGES)
def test_new_slides_fit_80x24(lang):
    from histreel import sheet, story

    i18n.set_language(lang)
    five = [(str(i), machine(f"host{i}", ALPHA if i == 0 else BETA)) for i in range(5)]
    facts = merge(five)
    facts["previous"]["rows"] = [["sehr-langer-programmname", 210, 143]] * 4
    found = [p for p in story.build(facts) if p.name in ("vorjahr", "rechner")]
    assert len(found) == 2
    for page in found:
        assert not sheet.draw(page, facts, 80, 22).problems, page.name


def test_system_numbers_add_up():
    def extras(source, since, hours):
        return {"packages": {"since": since, "installed": 10, "upgraded": 5, "removed": 1, "source": source},
                "boots": {"since": since, "boots": 4, "longest_hours": hours},
                "flatpak": {"since": since, "installed": 2, "updated": 3, "removed": 0, "runtimes": 1}}

    f = merge([("a", machine("a", BETA, **extras("dpkg.log", "2026-03-01", 30))),
               ("b", machine("b", BETA, **extras("dnf", "2026-01-15", 90)))])
    assert f["packages"] == {"since": "2026-01-15", "installed": 20, "upgraded": 10, "removed": 2,
                             "source": "dnf + dpkg.log"}
    assert f["boots"] == {"since": "2026-01-15", "boots": 8, "longest_hours": 90}
    assert f["flatpak"]["updated"] == 6
    for lang in i18n.LANGUAGES:
        i18n.set_language(lang)
        assert pages(anonymize(f))


@pytest.mark.parametrize("now, before, shown", [(1, 2, "-50"), (2, 2, "±0")])
def test_fewer_or_equal_commands_than_last_year(now, before, shown):
    from histreel import svg

    data = machine("a", history(20, ["ls"] * now) + history(20, ["ls"] * before, year=2025))
    labels = re.findall(r'aria-label="([^"]*)"', dict(pages(data))["vorjahr"])
    big = [t for t in labels if t.startswith(shown)]
    assert big, labels
    assert all(c == " " or c in svg._faces()["black"]["glyphs"] for c in big[0])
