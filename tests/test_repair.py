"""Bereinigen und Schreiben: die einzigen Stellen, die Dateien des Benutzers ändern. Alle Daten sind erfunden."""
import asyncio
import os
import stat

import pytest

from histreel import repair
from histreel.check import write_rc
from histreel.clean import clean
from histreel.sources import load

BASH = (b"#1790000001\nls\n#1790000002\nqpdf --password=Geheim1234 a b\n#1790000003\npwd\n"
        b"#1790000004\ncurl -H 'Authorization: Bearer abc123def456ghi789' https://x\n")
ZSH = (b": 1790000001:0;ls\n: 1790000002:0;curl -H 'Authorization: Bearer abc123def456ghi789' \\\nhttps://x\n"
       b": 1790000003:0;pwd\n")
FISH = b"- cmd: ls\n  when: 1790000001\n- cmd: qpdf --password=Geheim1234 a\n  when: 1790000002\n  paths:\n    - a\n- cmd: pwd\n  when: 1790000003\n"


def home(tmp_path, **files):
    for name, data in files.items():
        path = tmp_path / name.replace("__", "/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return str(tmp_path)


def run(path, env=None):
    jobs = repair.plan(load(path, {}), env or {})
    return jobs, [(job, repair.apply(job)) for job in jobs if job.chosen and not job.note]


def test_bash_removes_secret_entries_with_their_timestamps(tmp_path):
    h = home(tmp_path, **{".bash_history": BASH})
    jobs, done = run(h)
    assert [(j.kind, j.remove, j.keep) for j in jobs] == [("lines", 2, 2)]
    assert done[0][1] == (2, 2)
    left = (tmp_path / ".bash_history").read_bytes()
    assert left == b"#1790000001\nls\n#1790000003\npwd\n"
    assert stat.S_IMODE(os.stat(tmp_path / ".bash_history").st_mode) == 0o600
    assert sorted(os.listdir(tmp_path)) == [".bash_history"]          # keine Hilfsdatei, keine Sicherung
    assert repair.plan(load(h, {}), {}) == []                         # danach nichts mehr zu tun


def test_bash_without_timestamps_and_zsh_and_fish_and_nu(tmp_path):
    h = home(tmp_path, **{".bash_history": b"ls\nqpdf --password=Geheim1234 a\npwd\n", ".zsh_history": ZSH,
                          ".local__share__fish__fish_history": FISH, ".config__nushell__history.txt": b"ls\nqpdf --password=Geheim1234 a\n"})
    run(h)
    assert (tmp_path / ".bash_history").read_bytes() == b"ls\npwd\n"
    assert (tmp_path / ".zsh_history").read_bytes() == b": 1790000001:0;ls\n: 1790000003:0;pwd\n"       # samt Fortsetzungszeile
    assert (tmp_path / ".local/share/fish/fish_history").read_bytes() == b"- cmd: ls\n  when: 1790000001\n- cmd: pwd\n  when: 1790000003\n"
    assert (tmp_path / ".config/nushell/history.txt").read_bytes() == b"ls\n"
    for name in (".bash_history", ".zsh_history", ".local/share/fish/fish_history", ".config/nushell/history.txt"):
        assert b"Geheim1234" not in (tmp_path / name).read_bytes() and b"abc123def456" not in (tmp_path / name).read_bytes()


def test_leftover_copies_are_deleted_but_never_the_used_histfile(tmp_path):
    h = home(tmp_path, **{".bash_history": b"ls\n", ".bash_history-22798.tmp": BASH, ".bash_history-1.tmp": b"ls\n",
                          ".bash_history-7.tmp": BASH})
    jobs = repair.plan(load(h, {}), {"HISTFILE": str(tmp_path / ".bash_history-7.tmp")})
    by = {os.path.basename(j.path): j for j in jobs}
    assert by[".bash_history-22798.tmp"].kind == "delete" and by[".bash_history-22798.tmp"].chosen
    assert by[".bash_history-1.tmp"].kind == "delete" and not by[".bash_history-1.tmp"].chosen      # ohne Geheimnis: nicht vorgewählt
    assert by[".bash_history-7.tmp"].kind == "lines"            # die benutzte Datei ist keine Kopie
    for job in jobs:
        if job.chosen:
            repair.apply(job)
    assert not (tmp_path / ".bash_history-22798.tmp").exists() and (tmp_path / ".bash_history-1.tmp").exists()
    assert b"Geheim1234" not in (tmp_path / ".bash_history-7.tmp").read_bytes()


def test_apply_reads_the_file_again_and_keeps_what_was_added_meanwhile(tmp_path):
    h = home(tmp_path, **{".bash_history": BASH})
    job = repair.plan(load(h, {}), {})[0]
    with open(tmp_path / ".bash_history", "ab") as fh:
        fh.write(b"#1790000009\nneuer-befehl\n")
    repair.apply(job)
    assert (tmp_path / ".bash_history").read_bytes().endswith(b"#1790000009\nneuer-befehl\n")
    assert b"Geheim1234" not in (tmp_path / ".bash_history").read_bytes()


def test_symlinked_history_is_rewritten_in_place_of_the_target(tmp_path):
    (tmp_path / "echt").mkdir()
    (tmp_path / "echt" / "h").write_bytes(BASH)
    os.symlink(tmp_path / "echt" / "h", tmp_path / ".bash_history")
    run(str(tmp_path))
    assert os.path.islink(tmp_path / ".bash_history") and b"Geheim1234" not in (tmp_path / "echt" / "h").read_bytes()


def test_databases_are_reported_not_touched(tmp_path):
    import sqlite3
    db = tmp_path / ".local/share/atuin/history.db"
    db.parent.mkdir(parents=True)
    con = sqlite3.connect(db)
    con.execute("create table history (id text, timestamp integer, duration integer, exit integer, command text, cwd text, session text, hostname text, deleted_at integer)")
    con.execute("insert into history values ('1', 1790000000000000000, 1, 0, 'qpdf --password=Geheim1234 a', '/', 's', 'h', null)")
    con.commit()
    con.close()
    jobs, done = run(str(tmp_path))
    assert jobs and jobs[0].note and not jobs[0].chosen and done == []
    assert sqlite3.connect(db).execute("select count(*) from history").fetchone()[0] == 1


def test_nothing_to_do_changes_nothing(tmp_path):
    h = home(tmp_path, **{".bash_history": b"#1790000001\nls\n"})
    before = os.stat(tmp_path / ".bash_history").st_mtime_ns
    assert repair.plan(load(h, {}), {}) == []
    assert os.stat(tmp_path / ".bash_history").st_mtime_ns == before


def test_write_rc_keeps_a_backup_and_is_idempotent(tmp_path):
    (tmp_path / ".bashrc").write_text("# mein rc\nHISTSIZE=100\n")
    path, backup = write_rc(str(tmp_path), "bash", 24)
    assert backup.endswith(".bashrc.histreel-bak") and open(backup).read() == "# mein rc\nHISTSIZE=100\n"
    new = (tmp_path / ".bashrc").read_text()
    assert "HISTCONTROL=ignoreboth" in new and "shopt -s histappend" in new and new.startswith("# mein rc\n")
    assert write_rc(str(tmp_path), "bash", 24) is None


def test_bashrc_with_ignoredups_gets_ignoreboth_in_place(tmp_path):
    from histreel.check import check
    findings, diff = check("bash", "HISTCONTROL=ignoredups\n", 24)
    assert "-HISTCONTROL=ignoredups" in diff and "+HISTCONTROL=ignoreboth" in diff
    spaced = [ok for ok, sentence in check("bash", "HISTCONTROL=ignorespace\n", 24)[0] if "HISTCONTROL" in sentence]
    assert spaced == [True]


def test_tui_flow_cleans_and_rescans(tmp_path):
    pytest.importorskip("textual")
    from histreel.tips import private_tips
    from histreel.tui import Histreel
    h = home(tmp_path, **{".bash_history": BASH, ".bash_history-9.tmp": BASH, ".bashrc": b"HISTSIZE=100\n"})
    sources = load(h, {})
    cleaned = clean(sources)

    async def run_it():
        app = Histreel(cleaned, 2026, lambda y: {}, home=h, private=private_tips(sources, h, {}),
                       jobs=lambda: repair.plan(load(h, {}), {}), rescan=lambda: private_tips(load(h, {}), h, {}))
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press("4")
            await pilot.pause()
            descriptions = {b.binding.description for b in app.active_bindings.values()}
            assert "Bereinigen" in descriptions
            await pilot.press("b")
            await pilot.pause()
            await pilot.press("v")                  # Zeilen ansehen ändert nichts
            await pilot.press("tab")                # im Dialog wechselt Tab nicht die Ansicht
            await pilot.pause()
            assert app.current_view() == "tipps"
            assert b"Geheim1234" in (tmp_path / ".bash_history").read_bytes()
            await pilot.press("n")                  # Abbrechen
            await pilot.pause()
            assert b"Geheim1234" in (tmp_path / ".bash_history").read_bytes()
            await pilot.press("b", "j")
            await pilot.pause()
            assert b"Geheim1234" not in (tmp_path / ".bash_history").read_bytes() and not (tmp_path / ".bash_history-9.tmp").exists()
            await pilot.press("enter")
            await pilot.pause()
            assert app.private == []
            await pilot.press("3")
            await pilot.pause()
            assert "Schreiben" in {b.binding.description for b in app.active_bindings.values()}
            await pilot.press("s", "j", "enter")
            await pilot.pause()
            assert "HISTCONTROL=ignoreboth" in (tmp_path / ".bashrc").read_text() and (tmp_path / ".bashrc.histreel-bak").exists()

    asyncio.run(run_it())


def test_other_shells_counts_without_crashing():
    assert repair.other_shells() >= 0 and repair.own_shell({"SHELL": "/usr/bin/bash"}) == "bash"
