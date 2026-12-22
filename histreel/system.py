"""Quellen jenseits der Shell: Paketlog (pacman, dpkg, dnf5), git, Journal.

Alle liefern nur Zahlen. Keine Paketnamen, Repo-Namen, Commit-Texte oder
Flatpak-Refs verlassen dieses Modul.
"""
import contextlib
import datetime as dt
import glob
import gzip
import json
import os
import pathlib
import re
import sqlite3
import subprocess

PACMAN_LOG = "/var/log/pacman.log"
LINE = re.compile(r"\[(\d{4}-\d\d-\d\d)[^\]]*\] \[ALPM\] (installed|upgraded|removed) ")
FLATPAK_MESSAGE = "c7b39b1e006b464599465e105b361485"
AGENT = re.compile(r"^co-authored-by:.*\bclaude\b", re.I | re.M)
SKIP_DIRS = {"node_modules", "target", "_build"}
MAX_DEPTH = 5


def pacman(path, year):
    """Zahlen eines Jahres, ohne Paketnamen. None, wenn es nichts gibt."""
    count, first = {"installed": 0, "upgraded": 0, "removed": 0}, None
    try:
        with open(path, errors="replace") as fh:
            for line in fh:
                m = LINE.match(line)
                if m and m[1].startswith(f"{year}-"):
                    first = first or m[1]
                    count[m[2]] += 1
    except OSError:
        return None
    return {"since": first, **count} if first else None


# ---- apt und dnf -----------------------------------------------------------

DPKG_LOG = "/var/log/dpkg.log"
DPKG_LINE = re.compile(r"(\d{4}-\d\d-\d\d) [\d:]+ (install|upgrade|remove) ")
DNF5_DB = "/usr/lib/sysimage/libdnf5/transaction_history.sqlite"
# Aktionen in libdnf5: 1 Install, 2 Upgrade, 5 Remove
DNF5_KINDS = {1: "installed", 2: "upgraded", 5: "removed"}


def dpkg(path, year):
    """Wie pacman(), aus dpkg.log samt den rotierten Dateien (.1, .2.gz …)."""
    count, first = {"installed": 0, "upgraded": 0, "removed": 0}, None
    kinds = {"install": "installed", "upgrade": "upgraded", "remove": "removed"}
    for name in sorted(glob.glob(glob.escape(path) + "*")):
        try:
            with (gzip.open if name.endswith(".gz") else open)(name, "rt", errors="replace") as fh:
                for line in fh:
                    m = DPKG_LINE.match(line)
                    if m and m[1].startswith(f"{year}-"):
                        first = min(first or m[1], m[1])
                        count[kinds[m[2]]] += 1
        except (OSError, EOFError):
            continue
    return {"since": first, **count} if first else None


def dnf5(path, year):
    """Wie pacman(), aus der Transaktionsdatenbank von dnf5, nur lesend."""
    start, end = dt.datetime(year, 1, 1).timestamp(), dt.datetime(year + 1, 1, 1).timestamp()
    query = ("select i.action_id, count(*), min(t.dt_begin) from trans t join trans_item i on i.trans_id = t.id "
             "where t.state_id = 2 and t.dt_begin >= ? and t.dt_begin < ? group by i.action_id")
    try:
        with contextlib.closing(sqlite3.connect(pathlib.Path(path).absolute().as_uri() + "?mode=ro", uri=True)) as db:
            rows = db.execute(query, (start, end)).fetchall()
    except sqlite3.Error:
        return None
    count, first = {"installed": 0, "upgraded": 0, "removed": 0}, None
    for action, n, earliest in rows:
        if action in DNF5_KINDS:
            count[DNF5_KINDS[action]] += n
            first = min(first or earliest, earliest)
    return {"since": dt.date.fromtimestamp(first).isoformat(), **count} if first else None


def package_log(candidates=None):
    """(Name, Pfad, Leser) der ersten vorhandenen Paketquelle oder None."""
    for name, path, reader in candidates or (("pacman.log", PACMAN_LOG, pacman), ("dpkg.log", DPKG_LOG, dpkg),
                                             ("dnf", DNF5_DB, dnf5)):
        if os.path.exists(path):
            return name, path, reader
    return None


# ---- git -------------------------------------------------------------------

def repositories(home):
    """Arbeitsverzeichnisse unter home. Bleibt auf demselben Dateisystem (keine
    Netzlaufwerke), folgt keinen Verweisen und lässt versteckte Ordner aus."""
    device = os.stat(home).st_dev
    base = home.rstrip(os.sep).count(os.sep)
    for root, dirs, files in os.walk(home):
        if ".git" in dirs or ".git" in files:
            yield root
        keep = []
        if root.count(os.sep) - base < MAX_DEPTH:
            for d in dirs:
                if d.startswith(".") or d in SKIP_DIRS:
                    continue
                try:
                    if os.lstat(os.path.join(root, d)).st_dev == device:
                        keep.append(d)
                except OSError:
                    pass
        dirs[:] = keep


def _git(home, *args):
    env = {**os.environ, "HOME": home, "XDG_CONFIG_HOME": os.path.join(home, ".config"), "GIT_OPTIONAL_LOCKS": "0"}
    try:
        done = subprocess.run(["git", *args], env=env, capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


def git(home, year, ids=False):
    """Eigene Commits eines Jahres über alle Repos, jeder einmal. None, wenn es keine gibt."""
    default = _git(home, "config", "--global", "--get", "user.email").strip().lower()
    seen, repos, first = {}, 0, None
    for repo in repositories(home):
        mine = {default, _git(home, "-C", repo, "config", "--get", "user.email").strip().lower()} - {""}
        if not mine:
            continue
        # keine Signaturprüfung und kein fsmonitor: fremde Repo-Einstellungen starten nichts
        log = _git(home, "-C", repo, "-c", "core.fsmonitor=false", "log", "--branches", "--tags", "--remotes",
                   "HEAD", "--no-merges", "--no-show-signature", f"--since-as-filter={year}-01-01T00:00:00",
                   "--format=%H%x00%ae%x00%at%x00%B%x1e")
        new = 0
        for record in log.split("\x1e"):
            parts = record.strip("\n").split("\x00")
            if len(parts) != 4 or parts[0][:16] in seen or parts[1].lower() not in mine:
                continue
            day = dt.date.fromtimestamp(int(parts[2]))
            if day.year != year:
                continue
            seen[parts[0][:16]] = int(bool(AGENT.search(parts[3])))
            new += 1
            first = min(first or day, day)
        repos += bool(new)
    if not seen:
        return None
    if ids:     # zum Zusammenführen: gekürzte Prüfsumme -> mit Agent
        return {"since": first.isoformat(), "ids": seen, "repos": repos}
    return {"since": first.isoformat(), "commits": len(seen), "with_agent": sum(seen.values()), "repos": repos}


# ---- Journal ---------------------------------------------------------------

def boots(document, year):
    """Aus `journalctl --list-boots -o json`: Starts und längste Laufzeit."""
    try:
        entries = [(int(b["first_entry"]), int(b["last_entry"])) for b in json.loads(document)]
    except (ValueError, KeyError, TypeError):
        return None
    found = [(a, b) for a, b in entries if dt.date.fromtimestamp(a / 1e6).year == year]
    if not found:
        return None
    return {"since": dt.date.fromtimestamp(min(a for a, _ in found) / 1e6).isoformat(), "boots": len(found),
            "longest_hours": round(max(b - a for a, b in found) / 3.6e9)}


def flatpak(lines, year):
    """Aus den Flatpak-Meldungen im Journal (JSON-Zeilen). Anwendungen und
    Laufzeiten getrennt, Downloads zählen nicht."""
    kinds = {"deploy install": "installed", "deploy update": "updated", "uninstall": "removed"}
    count, first = {"installed": 0, "updated": 0, "removed": 0, "runtimes": 0}, None
    for line in lines:
        try:
            entry = json.loads(line)
            day = dt.date.fromtimestamp(int(entry["__REALTIME_TIMESTAMP"]) / 1e6)
            kind, ref = kinds.get(entry.get("OPERATION")), str(entry.get("REF", "")).split("/")[0]
        except (ValueError, KeyError, TypeError):
            continue
        if day.year != year or not kind or ref not in ("app", "runtime"):
            continue
        if ref == "app":
            count[kind] += 1
        elif kind != "removed":
            count["runtimes"] += 1
        else:
            continue
        first = min(first or day, day)
    return {"since": first.isoformat(), **count} if first else None


def _journalctl(*args):
    try:
        done = subprocess.run(["journalctl", "-q", *args], capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.decode("utf-8", "replace")


def journal(year):
    """(Starts, Flatpak) aus dem Journal; je None, wenn nichts zu lesen ist."""
    started = boots(_journalctl("--list-boots", "-o", "json"), year)
    lines = _journalctl("-o", "json", f"MESSAGE_ID={FLATPAK_MESSAGE}", "--output-fields=OPERATION,REF",
                        f"--since={year}-01-01", f"--until={year + 1}-01-01")
    return started, flatpak(lines.splitlines(), year)
