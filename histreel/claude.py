"""Befehle, die Claude ins Terminalfeld geschickt hat, aus den Claude-Code-Transkripten.

Sie landen in der History, obwohl sie niemand getippt hat. Gelesen werden nur
Befehl und Uhrzeit dieser Aufrufe. Weil das Durchsuchen dauert, merkt sich der
Zwischenspeicher beides je Transkript (nur für den Benutzer lesbar).
"""
import datetime as dt
import glob
import json
import mmap
import os
import tempfile

TOOL = "mcp__terminal__run_in_terminal"
BEFORE, AFTER = 5, 120      # Sekunden zwischen Aufruf und History-Eintrag (Rückfrage inklusive)


def _lines(path, needle):
    """Nur die Zeilen mit needle; Transkripte sind zusammen viele GB groß."""
    with open(path, "rb") as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as data:
        pos = data.find(needle)
        while pos >= 0:
            start = data.rfind(b"\n", 0, pos) + 1
            end = data.find(b"\n", pos)
            end = len(data) if end < 0 else end
            yield data[start:end]
            pos = data.find(needle, end)


def _calls(path):
    """[(Aufruf-ID, Zeit, Befehl)] eines Transkripts."""
    calls = []
    for line in _lines(path, TOOL.encode()):
        try:
            entry = json.loads(line)
            ts = dt.datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00")).timestamp()
            for part in entry["message"]["content"]:
                if part.get("type") == "tool_use" and part["name"] == TOOL:
                    calls.append([part["id"], ts, part["input"]["command"].strip()])
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return calls


def root(home, env):
    return env.get("CLAUDE_CONFIG_DIR") or os.path.join(home, ".claude")


def cache_path(env):
    return os.path.join(env.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "histreel", "claude.json")


def _load_cache(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_cache(path, data):
    try:
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        descriptor, temp = tempfile.mkstemp(dir=os.path.dirname(path))     # 0600
        with os.fdopen(descriptor, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.replace(temp, path)
    except OSError:
        pass                    # ohne Zwischenspeicher dauert es nur länger


def runs(home, env=None, since=0, cache=None):
    """Befehlszeile -> Zeiten der Aufrufe. Dateien, die vor since endeten, bleiben zu.

    cache ist eine Datei, in der die Funde je Transkript stehen; unveränderte
    Transkripte werden dann nicht noch einmal gelesen.
    """
    env = os.environ if env is None else env
    known = _load_cache(cache) if cache else {}
    seen = {}               # Pfad -> [Änderungszeit, Größe, Funde]
    calls = {}              # Aufruf-ID -> (Zeit, Befehl); Kopien in Transkripten zählen einmal
    for path in glob.iglob(os.path.join(glob.escape(root(home, env)), "projects", "**", "*.jsonl"), recursive=True):
        try:
            stat = os.stat(path)
            if stat.st_mtime < since - BEFORE:
                continue
            old = known.get(path)
            if old and old[:2] == [stat.st_mtime_ns, stat.st_size]:
                found_here = old[2]
            else:
                found_here = _calls(path) if stat.st_size else []
            seen[path] = [stat.st_mtime_ns, stat.st_size, found_here]
        except (OSError, ValueError):
            continue
        for ident, ts, cmd in found_here:
            calls[ident] = (ts, cmd)
    if cache and seen != known:
        _save_cache(cache, seen)
    found = {}
    for ts, cmd in calls.values():
        # mehrzeilige Aufrufe stehen je nach Shell als ein Eintrag oder zeilenweise in der History
        for line in {cmd, *(part.strip() for part in cmd.split("\n"))}:
            if line:
                found.setdefault(line, []).append(ts)
    return {line: sorted(times) for line, times in found.items()}
