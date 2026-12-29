"""Liest History-Dateien. Jede Quelle liefert Ereignisse, sonst nichts."""
import glob
import os
import re
import sqlite3
from dataclasses import dataclass

from .shellrc import histfiles, zdotdir


@dataclass(frozen=True)
class Event:
    ts: int | None          # Unixzeit, None = unbekannt oder nicht belastbar
    cmd: str
    imported: bool = False  # von der Quelle selbst als Import erkennbar


@dataclass
class Source:
    family: str             # bash, zsh, fish, nu, atuin
    path: str
    events: list
    error: str = ""


def _read(path):
    with open(path, "rb") as fh:
        return fh.read()


def parse_bash(data):
    """Mit HISTTIMEFORMAT steht vor jedem Eintrag '#<Zeit>'.

    Sobald Zeitstempel da sind, gehört alles bis zum nächsten zum selben
    Eintrag (mehrzeilige Befehle). Davor ist jede Zeile ein Eintrag.
    """
    events, ts, block = [], None, []

    def flush():
        cmd = "\n".join(block).strip()
        if cmd:
            events.append(Event(ts, cmd))
        block.clear()

    for line in data.decode("utf-8", "replace").split("\n"):
        if re.fullmatch(r"#\d{9,11}", line):
            flush()
            ts = int(line[1:])
        elif ts is None:
            if line.strip():
                events.append(Event(None, line.strip()))
        else:
            block.append(line)
    flush()
    return events


def unmetafy(data):
    """zsh speichert manche Bytes als 0x83, gefolgt vom Byte XOR 32."""
    if b"\x83" not in data:
        return data
    out, meta = bytearray(), False
    for b in data:
        if meta:
            out.append(b ^ 32)
            meta = False
        elif b == 0x83:
            meta = True
        else:
            out.append(b)
    return bytes(out)


def parse_zsh(data):
    events, ts, cur = [], None, None
    for line in unmetafy(data).decode("utf-8", "replace").split("\n"):
        if cur is None:
            m = re.match(r": *(\d+):\d+;(.*)", line)
            ts, cur = (int(m[1]), m[2]) if m else (None, line)
        else:
            cur += "\n" + line
        if cur.endswith("\\"):
            cur = cur[:-1]
            continue
        if cur.strip():
            events.append(Event(ts, cur.strip()))
        cur = None
    if cur and cur.strip():
        events.append(Event(ts, cur.strip()))
    return events


def _fish_unescape(s):
    return re.sub(r"\\(.)", lambda m: "\n" if m[1] == "n" else m[1], s)


def parse_fish(data):
    events = []
    for line in data.decode("utf-8", "replace").split("\n"):
        if line.startswith("- cmd: "):
            events.append([None, _fish_unescape(line[7:]).strip()])
        elif line.startswith("  when: ") and events and line[8:].strip().isdigit():
            events[-1][0] = int(line[8:])
    return [Event(ts, cmd) for ts, cmd in events if cmd]


def parse_nu(data):
    """history.txt von nushell: eine Zeile je Befehl, Umbrüche als <\\n>, keine Zeit."""
    lines = data.decode("utf-8", "replace").split("\n")
    return [Event(None, cmd) for line in lines if (cmd := line.replace("<\\n>", "\n").strip())]


def read_nu(path):
    """history.sqlite3 von nushell, Zeit in Millisekunden."""
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = con.execute("select start_timestamp, command_line from history").fetchall()
    finally:
        con.close()
    return [Event(ts // 1000 if ts else None, cmd.strip()) for ts, cmd in rows if cmd.strip()]


def read_atuin(path):
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = con.execute("select timestamp, exit, command from history where deleted_at is null").fetchall()
    finally:
        con.close()
    # exit = -1 und duration = -1 heißt bei atuin meist: importiert.
    return [Event(None if code == -1 else ts // 10**9, cmd.strip(), code == -1) for ts, code, cmd in rows if cmd.strip()]


def candidates(home, env=None):
    """(Familie, Pfad) aller History-Dateien unterhalb von home."""
    env = os.environ if env is None else env
    data = env.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")
    found = []
    # auch liegengebliebene Kopien wie .bash_history-1234.tmp
    found += [("bash", p) for p in sorted(glob.glob(os.path.join(glob.escape(home), ".bash_history*")))]
    for folder in dict.fromkeys((zdotdir(home, env), home)):
        for name in (".zsh_history", ".zhistory", ".histfile"):
            found.append(("zsh", os.path.join(folder, name)))
    found += histfiles(home, env)
    found.append(("fish", os.path.join(data, "fish", "fish_history")))
    config = env.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    for name in ("history.txt", "history.sqlite3"):
        found.append(("nu", os.path.join(config, "nushell", name)))
    found.append(("atuin", os.path.join(data, "atuin", "history.db")))
    unique = {}
    for f, p in found:
        if os.path.isfile(p):
            unique.setdefault(os.path.realpath(p), (f, p))
    return list(unique.values())


def load(home, env=None):
    parsers = {"bash": parse_bash, "zsh": parse_zsh, "fish": parse_fish, "nu": parse_nu}
    out = []
    for family, path in candidates(home, env):
        try:
            if family == "atuin":
                events = read_atuin(path)
            elif path.endswith(".sqlite3"):
                events = read_nu(path)
            else:
                events = parsers[family](_read(path))
            out.append(Source(family, path, events))
        except (OSError, sqlite3.Error) as e:
            out.append(Source(family, path, [], str(e)))
    return out
