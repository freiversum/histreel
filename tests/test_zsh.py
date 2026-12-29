"""zsh: Orte der History, Zeitstempel, Prüfung. Alle Daten sind erfunden."""
import os

import pytest

from histreel import repair, tips
from histreel.__main__ import main
from histreel.check import check, inspect, shells, write_rc
from histreel.clean import clean
from histreel.shellrc import histfiles, read, zdotdir
from histreel.sources import load

T = 1_790_000_000
DATED = f": {T}:0;ls\n: {T + 60}:0;API_TOKEN=abc123456 deploy\n"
PLAIN = "ls\nAPI_TOKEN=abc123456 deploy\n"


def put(root, **files):
    for name, text in files.items():
        path = root / name.replace("__", "/").replace("DOT", ".")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return str(root)


def paths(home, env):
    return [os.path.relpath(s.path, home) for s in load(home, env)]


@pytest.mark.parametrize("line", [
    "HISTFILE=~/.local/state/zsh/history", 'export HISTFILE="$HOME/.local/state/zsh/history"  # eigener Ort',
    'HISTFILE="${XDG_STATE_HOME:-$HOME/.local/state}/zsh/history"',
    'export XDG_STATE_HOME="$HOME/.local/state"\nHISTFILE=$XDG_STATE_HOME/zsh/history'])
def test_histfile_from_zshrc(tmp_path, line):
    h = put(tmp_path, DOTzshrc=line + "\n", DOTlocal__state__zsh__history=DATED)
    assert paths(h, {}) == [".local/state/zsh/history"]


def test_zdotdir_from_zshenv_or_environment(tmp_path):
    h = put(tmp_path, DOTzshenv='export ZDOTDIR="$HOME/.config/zsh"\n', DOTconfig__zsh__DOTzsh_history=DATED,
            DOTconfig__zsh__DOTzshrc="setopt EXTENDED_HISTORY HIST_IGNORE_SPACE\n")
    assert zdotdir(h, {}) == str(tmp_path / ".config/zsh")
    assert paths(h, {}) == [".config/zsh/.zsh_history"] == paths(h, {"ZDOTDIR": str(tmp_path / ".config/zsh")})
    name, findings, _ = inspect(h, ["zsh"], 24)[0]
    assert name == ".config/zsh/.zshrc" and findings[0][0]
    path, _ = write_rc(h, "zsh", 24)
    assert path == str(tmp_path / ".config/zsh/.zshrc") and not (tmp_path / ".zshrc").exists()
    assert any("schon aktiv" in line for line in tips.space_advice(h, {"zsh"}))


def test_histfile_variable_and_no_duplicates(tmp_path):
    h = put(tmp_path, DOTzsh_history=DATED, state__history=DATED, DOTzshrc="HISTFILE=~/.zsh_history\n")
    assert paths(h, {}) == [".zsh_history"]
    env = {"HISTFILE": str(tmp_path / "state/history"), "SHELL": "/usr/bin/zsh"}
    assert paths(h, env) == [".zsh_history", "state/history"]
    assert histfiles(h, {**env, "SHELL": "/bin/tcsh"}) == [("zsh", str(tmp_path / ".zsh_history"))]


def test_unknown_variables_are_no_path(tmp_path):
    h = put(tmp_path, DOTzshrc="HISTFILE=$SOMEWHERE/history\nHISTFILE=$(mktemp)\n")
    assert histfiles(h, {}) == []


@pytest.mark.parametrize("rc, stamped, appends", [
    ("", False, False), ("setopt EXTENDED_HISTORY", True, False), ("setopt appendhistory \\\n  extended_history", True, False),
    ("set -o extendedhistory", True, False), ("setopt share_history", True, True), ("source $ZSH/oh-my-zsh.sh", True, True),
    ("setopt EXTENDED_HISTORY INC_APPEND_HISTORY_TIME", True, True), ("setopt share_history\nsetopt NO_SHARE_HISTORY", False, False),
    ("setopt extended_history; setopt inc_append_history", True, True), ("# setopt extended_history", False, False)])
def test_options(rc, stamped, appends):
    findings, diff = check("zsh", rc + "\n", 24)
    assert [ok for ok, _ in findings[:2]] == [stamped, appends]
    assert ("+setopt EXTENDED_HISTORY" in diff) is not stamped


def test_dated_history_proves_the_option():
    assert check("zsh", "source ~/history.zsh\n", 24, True)[0][0][0]
    assert not check("zsh", "unsetopt extended_history\n", 24, True)[0][0][0]
    assert check("bash", "", 24, True)[0][0] == (True, "Zeitstempel aktiv")


def test_oh_my_zsh_limits_and_line_numbers():
    values, where, _ = read("setopt a \\\n b\nHISTSIZE=100\nsource ~/.oh-my-zsh/oh-my-zsh.sh\nSAVEHIST=7\n")
    assert values == {"HISTSIZE": "50000", "SAVEHIST": "7"} and where == {"HISTSIZE": 2, "SAVEHIST": 4}


def test_which_shells_are_checked(tmp_path):
    h = put(tmp_path, DOTbash_history=f"#{T}\nls\n", DOTzsh_history=PLAIN)
    cleaned = clean(load(h, {}))
    assert shells(cleaned, h) == ["bash"] and cleaned.dated() == {"bash"}      # zsh nicht eingerichtet
    put(tmp_path, DOTzshrc="")
    assert shells(cleaned, h) == ["bash", "zsh"]


def test_newest_file_decides_about_dates(tmp_path):
    h = put(tmp_path, DOTzhistory=DATED, DOTzsh_history=PLAIN)
    os.utime(tmp_path / ".zhistory", (1, 1))
    assert clean(load(h, {})).dated() == set()


@pytest.mark.parametrize("command", [[], ["export"]])
def test_undated_history_names_the_fix(tmp_path, capsys, command):
    pytest.importorskip("textual")
    h = put(tmp_path, DOTzsh_history=PLAIN)
    assert main(["--lang", "de", "--home", h, *command]) == 1
    out, err = capsys.readouterr()
    assert "setopt EXTENDED_HISTORY" in err and "~/.zshrc" in err and "abc123456" not in out + err
    assert ("API_TOKEN=•••••• deploy" in out) is (not command)       # Funde nie beim Export
    assert os.listdir(h) == [".zsh_history"]


def test_check_and_sources_without_dates(tmp_path, capsys):
    h = put(tmp_path, DOTzsh_history=PLAIN)
    assert main(["--lang", "de", "--home", h, "check"]) == 0
    out = capsys.readouterr().out
    assert "✘ Ohne EXTENDED_HISTORY" in out and "+setopt EXTENDED_HISTORY" in out and "+HISTSIZE=1000000" in out
    assert "reicht" not in out
    assert main(["--lang", "en", "--home", h, "sources"]) == 0
    assert "zsh does not store dates by default" in capsys.readouterr().out
    main(["--lang", "de", "--home", h, "check"])


def test_clean_up_reads_umlauts(tmp_path):
    raw = f": {T}:0;tool --token=".encode() + "Grüße1Ü".encode().replace(b"\x9c", b"\x83\xbc").replace(b"\x9f", b"\x83\xbf") + b"\n: 1:0;ls\n"
    (tmp_path / ".zsh_history").write_bytes(raw)
    job, = repair.plan(load(str(tmp_path), {}), {})
    assert job.shown == ["tool --token=••••••\n"] or job.shown == ["tool --token=••••••"]
    assert repair.apply(job) == (1, 1) and (tmp_path / ".zsh_history").read_bytes() == b": 1:0;ls\n"


def test_manjaro_defaults(tmp_path, capsys):
    rc = "if [[ -e /usr/share/zsh/manjaro-zsh-config ]]; then\n  source /usr/share/zsh/manjaro-zsh-config\nfi\n"
    h = put(tmp_path, DOTzhistory=PLAIN, DOTzshrc=rc)
    findings, diff = check("zsh", rc, 24)
    assert [ok for ok, _ in findings[:4]] == [False, True, True, False]
    assert "+unsetopt HIST_IGNORE_ALL_DUPS" in diff and "INC_APPEND" not in diff
    assert main(["--lang", "de", "--home", h, "sources"]) == 0
    out = capsys.readouterr().out
    assert "setopt EXTENDED_HISTORY" in out and "unsetopt HIST_IGNORE_ALL_DUPS" in out
    write_rc(h, "zsh", 24)
    assert write_rc(h, "zsh", 24) is None


def test_no_duplicate_hint_by_default():
    assert "ALL_DUPS" not in check("zsh", "setopt hist_ignore_dups\n", 24)[1]
