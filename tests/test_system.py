"""Zusatzquellen, History-Prüfung und Aliasse. Alle Daten sind erfunden."""
import asyncio
import datetime as dt
import json
import os
import shutil
import subprocess

import pytest

from histreel import system
from histreel.aliases import suggest
from histreel.check import check, inspect, pace
from histreel.clean import clean
from histreel.facts import build
from histreel.pages import build as pages
from histreel.sources import Event, Source


def stamp(*args):
    return int(dt.datetime(*args).timestamp() * 1e6)


def test_pacman(tmp_path):
    log = tmp_path / "pacman.log"
    log.write_text("[2025-12-31T10:00:00+0100] [ALPM] installed alt (1)\n"
                   "[2026-02-01T10:00:00+0100] [ALPM] installed neu (1)\n"
                   "[2026-02-02T10:00:00+0100] [ALPM] upgraded neu (1 -> 2)\n"
                   "[2026-02-02T10:00:00+0100] [PACMAN] starting full system upgrade\n")
    assert system.pacman(str(log), 2026) == {"since": "2026-02-01", "installed": 1, "upgraded": 1, "removed": 0}
    assert system.pacman(str(tmp_path / "fehlt"), 2026) is None


@pytest.mark.skipif(not shutil.which("git"), reason="git fehlt")
def test_git(tmp_path, monkeypatch):
    # makepkg setzt beides beim Bauen und blendet damit die Test-Identität aus
    monkeypatch.delenv("GIT_CONFIG_GLOBAL", raising=False)
    monkeypatch.delenv("GIT_CONFIG_SYSTEM", raising=False)
    home = tmp_path / "home"
    repo = home / "projekte" / "eins"
    repo.mkdir(parents=True)
    (home / ".gitconfig").write_text("[user]\n\temail = ich@example.org\n\tname = Ich\n")

    def git(cwd, *args, when="2026-03-01T12:00:00", mail="ich@example.org"):
        env = {**os.environ, "HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config"), "GIT_AUTHOR_DATE": when,
               "GIT_COMMITTER_DATE": when, "GIT_AUTHOR_EMAIL": mail, "GIT_AUTHOR_NAME": "x",
               "GIT_COMMITTER_EMAIL": mail, "GIT_COMMITTER_NAME": "x"}
        subprocess.run(["git", "-C", str(cwd), *args], env=env, check=True, capture_output=True)

    git(repo, "init", "-q")
    git(repo, "commit", "-q", "--allow-empty", "-m", "von Hand")
    git(repo, "commit", "-q", "--allow-empty", "-m", "mit Hilfe\n\nCo-Authored-By: Claude X <noreply@anthropic.com>")
    git(repo, "commit", "-q", "--allow-empty", "-m", "fremd", mail="wer@example.org")
    git(repo, "commit", "-q", "--allow-empty", "-m", "Vorjahr", when="2025-03-01T12:00:00")
    git(home, "clone", "-q", str(repo), str(home / "kopie"))        # dieselben Commits noch einmal
    os.symlink(repo, home / "verweis")
    hidden = home / ".versteckt" / "zwei"
    hidden.mkdir(parents=True)
    git(hidden, "init", "-q")
    git(hidden, "commit", "-q", "--allow-empty", "-m", "zählt nicht")

    assert system.git(str(home), 2026) == {"since": "2026-03-01", "commits": 2, "with_agent": 1, "repos": 1}
    assert system.git(str(home), 2024) is None


def test_boots():
    document = json.dumps([
        {"first_entry": stamp(2025, 12, 30), "last_entry": stamp(2025, 12, 31)},
        {"first_entry": stamp(2026, 1, 2, 8), "last_entry": stamp(2026, 1, 2, 20)},
        {"first_entry": stamp(2026, 1, 3, 8), "last_entry": stamp(2026, 1, 5, 8)},
    ])
    assert system.boots(document, 2026) == {"since": "2026-01-02", "boots": 2, "longest_hours": 48}
    assert system.boots("", 2026) is None


def test_flatpak():
    def line(operation, ref, when=stamp(2026, 4, 1)):
        return json.dumps({"__REALTIME_TIMESTAMP": str(when), "OPERATION": operation, "REF": ref})

    lines = [line("deploy install", "app/org.a/x86_64/stable"), line("deploy update", "app/org.a/x86_64/stable"),
             line("deploy update", "runtime/org.r/x86_64/1"), line("uninstall", "app/org.a/x86_64/stable"),
             line("pull", "app/org.a/x86_64/stable"), line("deploy update", "appstream2/x86_64"),
             line("deploy install", "app/org.b/x86_64/stable", stamp(2025, 4, 1)), "kein json"]
    assert system.flatpak(lines, 2026) == {"since": "2026-04-01", "installed": 1, "updated": 1, "removed": 1,
                                           "runtimes": 1}
    assert system.flatpak([], 2026) is None


RC = """HISTSIZE=1000
HISTFILESIZE=2000
export HISTTIMEFORMAT="%F %T "
  export HISTFILESIZE=10000        # größer
export HISTSIZE=${HISTFILESIZE}
"""


def test_history_check_takes_last_assignment():
    findings, diff = check("bash", RC, per_day=24)
    text = " | ".join(s for _, s in findings)
    assert "HISTFILESIZE 10000: reicht bei deinem Tempo etwa 14 Monate" in text
    assert "HISTSIZE 10000" in text and "2000" not in text
    assert "-  export HISTFILESIZE=10000        # größer" in diff.splitlines()
    assert "+  export HISTFILESIZE=-1        # größer" in diff.splitlines()      # an Ort und Stelle
    assert "+export HISTSIZE=-1" in diff.splitlines()
    assert "+shopt -s histappend" in diff.splitlines()
    assert "HISTTIMEFORMAT" not in "".join(x for x in diff.splitlines() if x[:1] in "+-")


def test_history_check_all_fine_and_zsh():
    good = 'HISTSIZE=-1\nHISTFILESIZE=-1\nHISTTIMEFORMAT="%F "\nshopt -s histappend\nHISTCONTROL=ignoreboth\n'
    findings, diff = check("bash", good, 24)
    assert all(ok for ok, _ in findings) and diff == ""
    findings, diff = check("zsh", "HISTSIZE=100\nsetopt share_history\n", 24)
    assert "+SAVEHIST=1000000" in diff and "EXTENDED_HISTORY" not in diff


def test_history_check_writes_nothing(tmp_path):
    (tmp_path / ".bashrc").write_text(RC)
    assert inspect(str(tmp_path), ["bash", "fish"], 24)[0][0] == ".bashrc"
    assert (tmp_path / ".bashrc").read_text() == RC
    assert sorted(os.listdir(tmp_path)) == [".bashrc"]


def cleaned(lines):
    t = int(dt.datetime(2026, 2, 1, 9).timestamp())
    return clean([Source("bash", "/x/.bash_history", [Event(t + i * 300, c) for i, c in enumerate(lines)])])


def test_pace_ignores_old_entries():
    day = 86400
    events = [Event(1_600_000_000, "ls")] + [Event(1_780_000_000 + i * day // 10, "ls") for i in range(100)]
    assert 9 < pace(clean([Source("bash", "/x/.bash_history", events)])) < 11


def test_alias_suggestions():
    lines = (["sudo pacman -Syu"] * 9 + ["ssh admin@server.example"] * 6 + ["ls -la"] * 30
             + ["curl https://u:geheim@example.org/x"] * 8 + ["export API_TOKEN=abc123456"] * 8)
    found = suggest(cleaned(lines), 2026, existing={"ps"}, which=lambda n: None)
    by_line = {line: (name, times, saved) for name, line, times, saved in found}
    assert set(by_line) == {"sudo pacman -Syu", "ssh admin@server.example"}
    name, times, saved = by_line["sudo pacman -Syu"]
    assert name != "ps" and times == 9 and saved == (16 - len(name)) * 9


def test_numbers_reach_receipt_and_stay_numbers():
    git = {"since": "2026-01-01", "commits": 4321, "with_agent": 4000, "repos": 7}
    apps = {"since": "2026-01-01", "installed": 1, "updated": 654, "removed": 0, "runtimes": 2}
    started = {"since": "2026-01-01", "boots": 87, "longest_hours": 30}
    f = build(cleaned(["ls"] * 3), 2026, git=git, boots=started, flatpak=apps)
    bon = dict(pages(f))["bon"]
    assert "Commits" in bon and "Neustarts" in bon
    for value in ("4321", "davon mit Claude", "654", "87"):
        assert value in bon
    assert "davon mit" not in dict(pages(build(cleaned(["ls"] * 3), 2026)))["bon"]


def test_receipt_names_late_starts():
    from histreel import story

    git = {"since": "2026-08-23", "commits": 5, "with_agent": 0, "repos": 1}
    started = {"since": "2026-01-02", "boots": 3, "longest_hours": 1}
    labels = [a for a, _ in story.receipt(build(cleaned(["ls"] * 3), 2026, git=git, boots=started)).more]
    assert "Commits ab 23.08." in labels and "Befehle ab 01.02." in labels
    assert "Neustarts" in labels          # ab Jahresanfang braucht keinen Zusatz


def test_tui_sources(tmp_path):
    pytest.importorskip("textual")
    from histreel.tui import Histreel

    (tmp_path / ".bashrc").write_text(RC)
    git = {"since": "2026-01-01", "commits": 4321, "with_agent": 4000, "repos": 7}

    async def run():
        app = Histreel(cleaned(["ssh admin@server.example"] * 8), 2026, git=lambda y: git, home=str(tmp_path))
        async with app.run_test(size=(80, 24)) as pilot:
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert app.facts()["git"] == git
            assert app.query_one("#p-git").display and app.query_one("#p-alias").display
            assert "server.example" in app.alias_panel().plain
            await pilot.press("n")
            assert "server.example" not in app.alias_panel().plain
            await pilot.press("d")
            assert not app.show_diff        # d gehört zur Ansicht Quellen
            await pilot.press("3", "d")
            assert app.show_diff

    asyncio.run(run())


def test_dpkg_with_rotated_logs(tmp_path):
    import gzip

    log = tmp_path / "dpkg.log"
    log.write_text("2026-03-02 10:00:00 upgrade neu:amd64 1 2\n2026-03-02 10:00:00 status installed neu:amd64 2\n"
                   "2026-03-03 10:00:00 remove alt:amd64 1 <none>\n2025-03-03 10:00:00 install x:amd64 <none> 1\n")
    with gzip.open(tmp_path / "dpkg.log.2.gz", "wt") as fh:
        fh.write("2026-01-15 09:00:00 install neu:amd64 <none> 1\n")
    assert system.dpkg(str(log), 2026) == {"since": "2026-01-15", "installed": 1, "upgraded": 1, "removed": 1}
    assert system.dpkg(str(tmp_path / "fehlt"), 2026) is None


def test_dnf5(tmp_path):
    import sqlite3

    path = tmp_path / "history.sqlite"
    db = sqlite3.connect(path)
    db.execute("create table trans (id integer, dt_begin integer, state_id integer)")
    db.execute("create table trans_item (trans_id integer, action_id integer)")
    when = int(dt.datetime(2026, 4, 1, 12).timestamp())
    db.executemany("insert into trans values (?,?,?)", [(1, when, 2), (2, when + 9, 3), (3, when - 400 * 86400, 2)])
    db.executemany("insert into trans_item values (?,?)", [(1, 1), (1, 1), (1, 2), (1, 5), (1, 6), (2, 1), (3, 1)])
    db.commit()
    db.close()
    assert system.dnf5(str(path), 2026) == {"since": "2026-04-01", "installed": 2, "upgraded": 1, "removed": 1}
    (tmp_path / "kaputt").write_text("kein sqlite")
    assert system.dnf5(str(tmp_path / "kaputt"), 2026) is None


def test_package_log_takes_the_first_present(tmp_path):
    (tmp_path / "b").write_text("")
    found = system.package_log([("a", str(tmp_path / "a"), None), ("b", str(tmp_path / "b"), None)])
    assert found[0] == "b" and system.package_log([("a", str(tmp_path / "a"), None)]) is None
