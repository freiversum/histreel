import datetime as dt
import stat
from collections import Counter

import pytest

from histreel import external, i18n, tips
from histreel.clean import Cleaned
from histreel.sources import Event, Source

T = int(dt.datetime(2026, 3, 1, 12).timestamp())
TOKEN = "tok_0123456789abcdef"


def stub(tmp_path, monkeypatch, name, script):
    path = tmp_path / name
    path.write_text("#!/bin/sh\n" + script)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setattr(external, "find", lambda n: str(path) if n == name else None)


def source(*commands):
    return [Source("bash", "/h/.bash_history", [Event(T, c) for c in commands])]


REPORT = f'echo \'[{{"Secret":"{TOKEN}","RuleID":"demo-token","StartLine":9}}]\''


@pytest.mark.parametrize("help_text, mode", [("  stdin    detect secrets from stdin", "stdin"), ("  detect   x", "detect")])
def test_gitleaks_both_call_styles(tmp_path, monkeypatch, help_text, mode):
    stub(tmp_path, monkeypatch, "gitleaks", f'''case "$1" in --help) echo "{help_text}";; {mode}) cat >/dev/null; {REPORT};; *) exit 1;; esac''')
    cmd = f"deploy {TOKEN}"
    assert external.gitleaks(["ls", cmd, cmd]) == {cmd: ("demo-token", TOKEN)}
    items = tips.private_tips(source("ls", cmd), str(tmp_path), {})[0].items
    assert items[0][1] == "deploy ••••••" and items[0][2] == TOKEN and TOKEN not in items[0][1]


@pytest.mark.parametrize("script", ["exit 1", "echo kein json", "exec sleep 5"])
def test_gitleaks_failures_change_nothing(tmp_path, monkeypatch, script):
    stub(tmp_path, monkeypatch, "gitleaks", script)
    real = external._run
    monkeypatch.setattr(external, "_run", lambda args, text=None, timeout=10: real(args, text, 1))
    assert external.gitleaks(["ls"]) == {}


def cleaned(*commands):
    return Cleaned([(T + 100 * i, c) for i, c in enumerate(commands)], Counter(), [])


def test_examples_rank_only_the_commands_of_the_year(tmp_path, monkeypatch):
    stub(tmp_path, monkeypatch, "tldr", '''[ "$1" = --version ] && { echo tealdeer 1.9.1; exit; }
printf -- '- Verbose:\\n\\n`%s --verbose`\\n' "$5"''')
    data = Cleaned([(T, "rsync a b"), (T - 400 * 86400, "scp a b")], Counter({"wget x": 50}), [])
    assert [t for t, _ in external.examples(["rsync a b"], ["scp a b", "wget x"])] == ["rsync"]
    assert [head.split(":")[0] for head, _ in tips.example_tips(data, 2026)[0].sections] == ["rsync"]


def test_short_gitleaks_values_are_ignored(tmp_path, monkeypatch):
    stub(tmp_path, monkeypatch, "gitleaks", '''case "$1" in --help) echo "  stdin  x";; *) echo '[{"Secret":"de","RuleID":"x"}]';; esac''')
    assert external.gitleaks(["loadkeys de"]) == {}
    stub(tmp_path, monkeypatch, "gitleaks", '''case "$1" in --help) echo "  stdin  x";; *) echo '[{"Secret":"0123456789ABCDEF","RuleID":"x"}]';; esac''')
    assert external.gitleaks(["git config user.signingkey=0123456789ABCDEF"]) == {}


def test_placeholders_are_no_secrets():
    assert external.is_dummy("YOUR_TOKEN_X") and external.is_dummy("<api-key>") and not external.is_dummy("ghp_token123abc")


def test_missing_programs():
    assert external.gitleaks(["ls"]) == {} and external.examples(["tar xf a"]) == [] and tips.example_tips(cleaned("ls"), 2026) == []


PAGE = """# tar

> Archive.

- List the contents:

`tar {{[-t|--list]}} -f {{a.tar}}`

- Extract:

`tar xf {{a.tar}}`

- Create with zstd:

`tar --zstd -cf {{a.tar.zst}} {{dir}}`

- Run a [s]ubcommand:

`tar {{subcommand}}`
"""


def test_tealdeer_shows_only_unused_examples(tmp_path, monkeypatch):
    (tmp_path / "tar.md").write_text(PAGE)
    stub(tmp_path, monkeypatch, "tldr", f'''[ "$1" = --version ] && {{ echo tealdeer 1.9.1; exit; }}
[ "$4" = en ] && [ "$5" = tar ] && cat {tmp_path}/tar.md || exit 1''')
    i18n.set_language("de")     # keine deutsche Seite: die englische
    found = external.examples(["tar xf a.tar", "tar -t -f b.tar", "nixda x"])
    assert found == [("tar", [("Create with zstd", "tar --zstd -cf a.tar.zst dir")])]
    tip = tips.example_tips(cleaned("tar xf a.tar", "tar -t -f b.tar"), 2026)[0]
    assert tip.sections[0][1][1] == "$ tar --zstd -cf a.tar.zst dir" and "CC BY" in tip.note


def test_other_tldr_clients_are_ignored(tmp_path, monkeypatch):
    stub(tmp_path, monkeypatch, "tldr", "echo tldr 3.4.4")
    assert external.tealdeer() is None
