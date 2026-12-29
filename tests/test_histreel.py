"""Alle Daten hier sind erfunden."""
import datetime as dt
import json
import sqlite3
import stat

from histreel import claude, tips
from histreel.__main__ import main
from histreel.clean import BURST, clean
from histreel.commands import programs
from histreel.facts import build, subcommand
from histreel.sources import Event, Source, load, parse_bash, parse_fish, parse_nu, parse_zsh, read_atuin

T = int(dt.datetime(2026, 3, 2, 10, 0).timestamp())     # ein Montag, 10 Uhr


def src(family, *events):
    return Source(family, f"/x/{family}", [Event(*e) for e in events])


def test_bash_with_and_without_timestamps():
    data = f"old one\nold two\n#{T}\nfor x in a\ndo echo\ndone\n#{T + 5}\nls\n".encode()
    assert parse_bash(data) == [Event(None, "old one"), Event(None, "old two"),
                                Event(T, "for x in a\ndo echo\ndone"), Event(T + 5, "ls")]


def test_zsh_extended_continuation_and_metafied():
    data = f": {T}:0;echo a \\\nb\n".encode() + b": %d:0;echo \xc3\x83\xa4\nplain\n" % (T + 1)
    events = parse_zsh(data)
    assert events[0] == Event(T, "echo a \nb")
    assert events[1] == Event(T + 1, "echo Ä")
    assert events[2] == Event(None, "plain")


def test_nu_plaintext():
    assert parse_nu(b"ls\necho 'a<\\n>b'\n") == [Event(None, "ls"), Event(None, "echo 'a\nb'")]


def test_nu_both_formats_are_found(tmp_path):
    conf = tmp_path / ".config" / "nushell"
    conf.mkdir(parents=True)
    (conf / "history.txt").write_text("ls\n")
    con = sqlite3.connect(conf / "history.sqlite3")
    con.execute("create table history (command_line text, start_timestamp integer)")
    con.executemany("insert into history values (?, ?)", [("pwd", T * 1000 + 624), ("old", None)])
    con.commit()
    con.close()
    sources = load(str(tmp_path), {})
    assert [s.family for s in sources] == ["nu", "nu"]
    assert sources[0].events == [Event(None, "ls")]
    assert sources[1].events == [Event(T, "pwd"), Event(None, "old")]


def test_claude_terminal_calls_are_read_once(tmp_path):
    def call(ident, ts, cmd, name=claude.TOOL):
        stamp = dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat().replace("+00:00", "Z")
        use = {"type": "tool_use", "id": ident, "name": name, "input": {"command": cmd}}
        return json.dumps({"timestamp": stamp, "message": {"content": [use]}})

    folder = tmp_path / ".claude" / "projects" / "p" / "sub"
    folder.mkdir(parents=True)
    lines = [call("a", T, "sudo pacman -Syu"), call("b", T + 9, "cd x\nmake"), call("c", T, "ls", "Bash"),
             "kaputt " + claude.TOOL]
    (folder / "s.jsonl").write_text("\n".join(lines))
    (folder / "kopie.jsonl").write_text(lines[0] + "\n")     # fortgesetzte Session
    (folder / "leer.jsonl").write_text("")
    runs = claude.runs(str(tmp_path), {})
    assert runs == {"sudo pacman -Syu": [T], "cd x\nmake": [T + 9], "cd x": [T + 9], "make": [T + 9]}
    assert claude.runs(str(tmp_path), {}, since=2**40) == {}

    cache = tmp_path / "cache" / "claude.json"
    assert claude.runs(str(tmp_path), {}, cache=str(cache)) == runs
    assert stat.S_IMODE(cache.stat().st_mode) == 0o600
    assert claude.runs(str(tmp_path), {}, cache=str(cache)) == runs
    (folder / "kopie.jsonl").write_text(call("d", T + 50, "pwd") + "\n")
    assert claude.runs(str(tmp_path), {}, cache=str(cache))["pwd"] == [T + 50]


def test_claude_lines_are_removed_once_per_call():
    runs = {"make": [T]}
    events = [(T + 2, "make"), (T + 40, "make"), (T + 2, "ls"), (None, "make")]
    c = clean([src("bash", *events), src("bash", *events)], runs)
    assert [s["claude"] for s in c.stats] == [1, 1]        # je Kopie, der zweite Aufruf war getippt
    assert c.timed == [(T + 2, "ls"), (T + 40, "make")]
    assert clean([src("bash", (T + 500, "make"), (T - 60, "make"))], runs).stats[0]["claude"] == 0


def test_every_secret_of_a_line_is_masked():
    assert tips.mask("A_TOKEN=abc123 B_SECRET=def987 x") == ("A_TOKEN=•••••• B_SECRET=•••••• x", "abc123 · def987")
    assert tips.mask("tool --password 'zwei Worte' --token=abcdef") == ("tool --password '••••••' --token=••••••", "zwei Worte · abcdef")
    assert tips.mask('P_TOKEN=ab"cd"ef x')[0] == "P_TOKEN=•••••• x"
    assert tips.mask("A_TOKEN=abc B_TOKEN=abcdef x")[0] == "A_TOKEN=•••••• B_TOKEN=•••••• x"
    assert tips.mask("A_TOKEN=abc123 run wert-eins wert-zwei", "wert-eins\nwert-zwei")[0] == "A_TOKEN=•••••• run •••••• ••••••"
    assert tips.mask("ls") is None


def test_secrets_are_found_and_never_shown():
    found = {
        "qpdf --password=Sommer2026 --decrypt a b": "--password ••••••",
        "curl -H 'Authorization: Bearer abc123def456ghi' x": "Authorization: Bearer ••••••",
        "sshpass -p hunter22 ssh pi": "sshpass -p ••••••",
        "mysql -u root -pgeheim99 db": "mysql -p••••••",
        "git clone https://ich:ge-heim@example.org/r.git": "https://…:••••••@…",
        "curl -u admin:ge-heim x": "-u …:••••••",
        "export API_TOKEN=abc123": "API_TOKEN=••••••",
        "echo ge-heim | sudo -S ls": "echo •••••• | sudo -S",
        "GITHUB_TOKEN=abc123 gh repo list": "GITHUB_TOKEN=••••••",
        "(S3_TOKEN2='abc 123' deploy)": "S3_TOKEN2=••••••",
        "MYSQL_PWD=abc123 mysql": "MYSQL_PWD=••••••",
        "GH_PAT=abc123 gh": "GH_PAT=••••••",
        "SSH_PRIVATE_KEY=abc123 x": "SSH_PRIVATE_KEY=••••••",
        "api_token=abc123 x": "api_token=••••••",
        "docker run --env=API_TOKEN=abc123 -eX=1 img": "API_TOKEN=••••••",
        "docker run -eAPI_TOKEN=abc123 img": "API_TOKEN=••••••",
        "set -gx API_TOKEN abc123": "API_TOKEN ••••••",
        "$env.API_TOKEN = 'abc123'": "API_TOKEN = ••••••",
    }
    for cmd, shown in found.items():
        assert tips.secret(cmd) == shown, cmd
    for cmd in ('qpdf --password="$PW" a', "qpdf --password-file=pw a", "docker login --password-stdin",
                "curl -H 'Authorization: Bearer $TOKEN' x", "curl -H 'Authorization: Bearer <token>' x",
                "export TOKEN_FILE=~/t", "mysql -u root -p db", "ssh user@host", "docker build --secret id=x,src=y .",
                "API_TOKEN=$(pass show x) deploy", "API_TOKEN=`pass x` deploy", 'API_TOKEN="$T" deploy', "TOKENIZERS_PARALLELISM=false x",
                "x max_token=512", "set -e API_TOKEN other", "OLDPWD=abc123 x", "set -gx API_TOKEN $T", "PATTERN=abc123 x"):
        assert tips.secret(cmd) is None, cmd


def test_private_tips_mask_values_and_name_copies(tmp_path):
    (tmp_path / ".bashrc").write_text("HISTCONTROL=ignoreboth\n")
    sources = [Source("bash", "/h/.bash_history", [Event(T, "qpdf --password=Sommer2026 a b")] * 2),
               Source("bash", "/h/.bash_history-1.tmp", [Event(None, "tool --token=abcdef99"), Event(None, "ls")])]
    secrets, copies = tips.private_tips(sources, str(tmp_path))
    text = repr((secrets.found, secrets.sections, secrets.now, secrets.later, copies, [i[:2] + i[3:] for i in secrets.items]))
    assert [i[2] for i in secrets.items] == ["Sommer2026", "abcdef99"] and "qpdf --password=••••••" in repr(secrets.items)
    assert "Sommer2026" not in text and "abcdef99" not in text
    assert secrets.count == "3 Zeilen" and copies.level == "danger"
    assert any("schon aktiv" in line for line in secrets.later)
    assert any("password-file" in line for line in secrets.later)
    assert tips.private_tips([Source("bash", "/h/.bash_history", [Event(T, "ls")])], str(tmp_path)) == []
    own = [Source("bash", "/h/.bash_history-work", [Event(T, "ls")]), Source("bash", "/h/.bash_history.bak", [Event(T, "ls")])]
    assert tips.private_tips(own, str(tmp_path), {}) == []
    chosen = [Source("bash", "/h/.bash_history-7.tmp", [Event(T, "ls")])]
    assert tips.private_tips(chosen, str(tmp_path), {"HISTFILE": "/h/.bash_history-7.tmp"}) == []
    assert any("history -d" in line for line in secrets.now)
    assert tips.habits(["cd ..", "cd -", "cd ~", "cd", "cd /x"], zoxide=True)["cd"] == 1


def test_habits_need_an_occasion(tmp_path):
    cmds = ["sudo pacman -Sy foo", "sudo pacman -Syu foo", "sudo pacman -Sy && ls"] + ["cd /x"] * 20 + ["ssh a@b"] * 5
    found = tips.habits(cmds, zoxide=True)
    assert (found["sy"], found["cd"], found["z"], found["ssh"], found["ssh_repeated"]) == (1, 20, 0, 5, 1)
    assert [t.key for t in tips.habit_tips(found)] == ["sy", "zoxide", "ssh"]
    assert [t.key for t in tips.habit_tips(tips.habits(cmds))] == ["sy", "ssh"]
    assert tips.habit_tips(tips.habits(["ls"], zoxide=True)) == [] == tips.habit_tips(None)
    (tmp_path / ".bashrc").write_text('eval "$(zoxide init bash)"\n')
    assert tips.zoxide_ready(str(tmp_path))
    (tmp_path / ".bashrc").write_text('eval "$(zoxide init bash --cmd cd)"\n')
    assert not tips.zoxide_ready(str(tmp_path))


def test_package_manager_habits():
    cases = {
        "sy": "yay -Sy foo", "pacforce": "sudo pacman -Rdd foo", "aurroot": "sudo paru -S foo",
        "aptkey": "curl -s u | sudo apt-key add -", "aptunsafe": "sudo apt-get install --allow-unauthenticated x",
        "dpkg": "sudo dpkg -i ./foo_1.0_all.deb", "nogpg": "sudo dnf install --nogpgcheck x",
        "rpm": "sudo rpm -ivh foo.rpm", "breaksys": "pip install x --break-system-packages",
    }
    for key, cmd in cases.items():
        found = tips.habits([cmd])
        assert found[key] == 1, key
        assert key in [t.key for t in tips.habit_tips(found)], key
    assert tips.habits(["sudo zypper --no-gpg-checks in x"])["nogpg"] == 1
    assert tips.habits(["sudo pacman -S --overwrite '*' x"])["pacforce"] == 1
    assert tips.habits(["sudo zypper up"])["zypperup"] == 0
    assert tips.habits(["sudo zypper up", "sudo zypper update -y", "sudo zypper dup"], tumbleweed=True)["zypperup"] == 2
    harmless = ["pacman -Syu", "pacman -Rns x", "yay -S x", "sudo apt install ./x.deb", "dpkg -l", "rpm -qa",
                "zypper up firefox", "echo dpkg -i x.deb", "man apt-key", "dnf upgrade"]
    assert not any(tips.habits(harmless, tumbleweed=True).values())


def test_tumbleweed_and_nushell_zoxide(tmp_path):
    release = tmp_path / "os-release"
    release.write_text('NAME="openSUSE Tumbleweed"\nID="opensuse-tumbleweed"\n')
    assert tips.is_tumbleweed(str(release))
    release.write_text("ID=fedora\n")
    assert not tips.is_tumbleweed(str(release))
    conf = tmp_path / ".config" / "nushell"
    conf.mkdir(parents=True)
    (conf / "env.nu").write_text("zoxide init nushell | save -f ~/.zoxide.nu\n")
    assert tips.zoxide_ready(str(tmp_path))


def test_fish_escapes():
    data = rb"- cmd: echo a\nb \\n" + f"\n  when: {T}\n  paths:\n    - x\n".encode()
    assert parse_fish(data) == [Event(T, "echo a\nb \\n")]


def test_atuin_imports_have_no_time(tmp_path):
    db = tmp_path / "history.db"
    con = sqlite3.connect(db)
    con.execute("create table history(timestamp int, exit int, command text, deleted_at int)")
    con.executemany("insert into history values (?,?,?,?)",
                    [(T * 10**9, 0, "ls", None), (T * 10**9, -1, "old", None), (T * 10**9, 0, "gone", 1)])
    con.commit()
    con.close()
    assert read_atuin(str(db)) == [Event(T, "ls"), Event(None, "old", True)]


def test_copies_count_once_but_repeats_stay():
    c = clean([src("bash", (T, "ls"), (T, "ls"), (T + 100, "pwd")), src("bash", (T, "ls"), (T + 100, "pwd"))])
    assert c.timed == [(T, "ls"), (T, "ls"), (T + 100, "pwd")]


def test_same_event_from_two_shell_families():
    c = clean([src("bash", (T, "ls"), (T + 600, "ls")), src("atuin", (T + 1, "ls"), (T + 60, "ls"))])
    assert c.timed == [(T, "ls"), (T + 60, "ls"), (T + 600, "ls")]


def test_burst_goes_to_archive():
    many = [(T, f"cmd{i}") for i in range(BURST + 1)]
    c = clean([src("fish", *many, (T + 3600, "ls"))])
    assert c.timed == [(T + 3600, "ls")]
    assert sum(c.archive.values()) == BURST + 1
    assert c.stats[0]["burst"] == BURST + 1


def test_flagged_imports_are_reported_as_imports():
    c = clean([src("atuin", (None, "ls", True))])
    assert (c.stats[0]["burst"], c.stats[0]["undated"], c.archive["ls"]) == (1, 0, 1)


def test_archive_copies_count_once():
    c = clean([src("bash", (None, "ls"), (None, "ls")), src("bash", (None, "ls"))])
    assert c.archive == {"ls": 2}


def test_machine_lines_are_dropped():
    c = clean([src("bash", (T, ":; (unset HISTFILE; true)"), (T, "cat /tmp/claude-1/x"), (T, "ls"))])
    assert c.timed == [(T, "ls")]
    assert c.stats[0]["machine"] == 2


def test_programs():
    assert programs("sudo -u root pacman -Syu") == ["pacman"]
    assert programs("LANG=C /usr/bin/ll -h | grep 'a|b' 2>&1 && ./run.sh & wait") == ["ls", "grep", "run.sh", "wait"]
    assert programs("cat <<EOF\nsecretword\nEOF") == ["cat"]
    assert programs("ls # rm -rf") == ["ls"]
    assert programs("for f in *; do echo $f; done") == ["echo"]
    assert programs("$(evil) --x") == []


def test_subcommands_are_allowlisted():
    assert subcommand("sudo pacman -S vim") == "pacman -S"
    assert subcommand("git -c x=y push origin secret") is None
    assert subcommand("git checkout my-secret-branch") == "git checkout"
    assert subcommand("ssh root@example.org") is None


def test_facts_leak_nothing():
    cmds = ["ssh admin@secret.example.org", "Hunter2geheim", "mysql -pTopsecret", "cat /home/me/private.txt"]
    facts = build(clean([src("bash", *((T + i * 90, c) for i, c in enumerate(cmds)))]), 2026, which=lambda n: n != "Hunter2geheim")
    text = json.dumps(facts)
    for secret in ("secret.example", "Hunter2", "Topsecret", "private.txt"):
        assert secret not in text


def test_facts_numbers():
    c = clean([src("bash", (T, "sudo ls | wc"), (T + 60, "git push"), (T + 86400, "git pull"), (T - 400 * 86400, "old"),
                   (None, "make"))])
    f = build(c, 2026, which=lambda n: True)
    assert (f["commands"], f["days"], f["sudo"], f["pipes"]) == (3, 2, 1, 1)
    assert f["top"][0] == ["git", 2]
    assert f["record_day"] == ["2026-03-02", 2]
    assert f["heat"][0][10] == 2
    assert f["follows"] == [["wc → git", 1]]
    assert f["years"] == {"2025": 1, "2026": 3}
    assert f["archive"] == {"commands": 1, "top": [["make", 1]]}


def test_empty_year():
    f = build(clean([src("bash", (None, "ls"))]), 2026)
    assert (f["commands"], f["record_day"], f["first"]) == (0, None, None)


def test_cli(tmp_path, capsys):
    (tmp_path / ".bash_history").write_text(f"#{T}\nls\n")
    out = tmp_path / "f.json"
    assert main(["--home", str(tmp_path), "facts", "-o", str(out)]) == 0
    assert json.loads(out.read_text())["commands"] == 1
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
    assert main(["--home", str(tmp_path), "sources"]) == 0
    assert ".bash_history" in capsys.readouterr().out


def test_cli_without_history(tmp_path):
    assert main(["--home", str(tmp_path), "sources"]) == 1


def test_new_rules_hit_and_spare_the_safe_forms():
    hit = {
        "sudoedit": ["sudo vim /etc/fstab", "sudo -E nano x"],
        "rmvar": ["rm -rf $DIR/cache", 'rm -rf "$HOME"/x', "rm -rf *", "rm -rf ~/*"],
        "privileged": ["docker run --privileged -it x", "podman run --rm --privileged x"],
        "insecure": ["curl -k https://x", "curl -sk https://x", "curl --insecure x", "wget --no-check-certificate x"],
        "hostkey": ["ssh -o StrictHostKeyChecking=no h", "ssh -o StrictHostKeyChecking no h"],
        "sudopip": ["sudo pip install x", "sudo pip3 install -U x"],
        "uselesscat": ["cat log | grep fehler", "cat a.txt | wc -l"],
        "kill9": ["kill -9 123", "sudo pkill -9 foo", "killall -KILL x"],
    }
    safe = ["sudoedit /etc/fstab", "vim x", "sudo vimdiff a b", 'rm -rf "${DIR:?}"/x', "rm -rf build/*", "rm -rf build", "rm file",
            "docker run --rm x", "curl -sSL x", "curl -o k.txt x", "ssh -o StrictHostKeyChecking=accept-new h", "pip install x",
            "sudo apt install pip", "cat a b | grep x", "cat -n f | grep x", "kill 123", "cat file", "echo kill -9 x"]
    for key, lines in hit.items():
        for line in lines:
            assert tips.habits([line])[key] == 1, (key, line)
    for line in safe:
        found = tips.habits([line])
        assert not any(found[k] for k in hit), (line, {k: found[k] for k in hit if found[k]})


def test_better_programs_count_only_when_installed():
    lines = ["cat notes.txt"] * 12 + ["ls -la"] * 12 + ["ls", "cat a | grep b"]
    assert tips.habits(lines)["catbat"] == 0 and tips.habits(lines)["lseza"] == 0
    found = tips.habits(lines, tools=["bat", "eza"])
    assert found["catbat"] == 12 and found["lseza"] == 12
    keys = [t.key for t in tips.habit_tips(found)]
    assert "catbat" in keys and "lseza" in keys
    assert tips.habit_tips({"kill9": 2, "uselesscat": 4}) == []        # unter der Schwelle
    assert [t.level for t in tips.habit_tips({"sudoedit": 1, "rmvar": 1})] == ["risk", "risk"]


def test_muster_prints_only_counts(tmp_path, capsys):
    (tmp_path / ".bash_history").write_text("\n".join([f"#{T + i}\nsudo vim /etc/x --password=Geheim123" for i in range(3)] + [f"#{T + 9}", "ls geheimer-ordner"]) + "\n")
    assert main(["--home", str(tmp_path), "muster", "--year", "2026"]) == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["rules"]["sudoedit"] >= 1 and set(data) == {"histreel", "year", "commands", "rules"}
    assert all(isinstance(n, int) for n in data["rules"].values())
    assert "Geheim123" not in out and "geheimer" not in out and str(tmp_path) not in out
