"""Alias-Vorschläge für oft getippte lange Zeilen.

Nur für den eigenen Bildschirm: Die Zeilen enthalten Argumente und Hosts und
gehören deshalb nie in Fakten oder Exporte.
"""
import datetime as dt
import os
import re
import shutil
from collections import Counter

from .facts import BUILTINS
from .shellrc import rc_path

MIN_TIMES, MIN_LENGTH = 5, 10
SECRET = re.compile(r"pass|token|secret|api[-_]?key|key=|://[^/\s]*@", re.I)
DEFINED = re.compile(r"^\s*alias\s+([\w.-]+)=", re.M)


def defined(home):
    """Schon vergebene Aliasnamen."""
    names = set()
    for rc in (".bashrc", ".bash_aliases", rc_path(home, "zsh")):
        try:
            with open(os.path.join(home, rc), encoding="utf-8", errors="replace") as fh:
                names.update(DEFINED.findall(fh.read()))
        except OSError:
            pass
    return names


def name_for(line, taken, which=shutil.which):
    words = [w for w in line.split() if w not in ("sudo", "doas")]
    if not words:
        return None
    initials = "".join(part[0] for part in re.split(r"[-_.]", os.path.basename(words[0])) if part)
    rest = [re.sub(r"[^a-z0-9]", "", w.lower().split("/")[-1].split("@")[-1]) for w in words[1:]]
    rest = [w for w in rest if w]
    base = (initials + "".join(w[0] for w in rest[:3])).lower()
    spare = "".join(rest)[1:] or "xz"
    for candidate in [base, *(base + spare[:i] for i in range(1, 4))]:
        candidate = re.sub(r"[^a-z0-9]", "", candidate)[:6]
        if len(candidate) >= 2 and candidate not in taken and candidate not in BUILTINS and not which(candidate):
            return candidate
    return None


def suggest(cleaned, year, existing=(), which=shutil.which, limit=5):
    """[(Name, Zeile, wie oft, gesparte Anschläge)], größte Ersparnis zuerst."""
    lines = Counter(cmd.strip() for ts, cmd in cleaned.timed if dt.datetime.fromtimestamp(ts).year == year)
    good = [(line, n) for line, n in lines.items()
            if n >= MIN_TIMES and len(line) >= MIN_LENGTH and "\n" not in line and not SECRET.search(line)]
    good.sort(key=lambda kv: (-len(kv[0]) * kv[1], kv[0]))
    taken, out = set(existing), []
    for line, n in good:
        name = name_for(line, taken, which)
        if name:
            taken.add(name)
            out.append((name, line, n, (len(line) - len(name)) * n))
        if len(out) == limit:
            break
    return sorted(out, key=lambda row: -row[3])
