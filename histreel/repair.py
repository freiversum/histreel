"""Bereinigen: Zeilen mit Geheimnissen aus den History-Dateien nehmen und alte Kopien löschen.

Das ist die einzige Stelle in Histreel, die History-Dateien ändert, und nur auf Befehl
in der TUI. Geschrieben wird über eine Hilfsdatei mit denselben Rechten und
os.replace, eine Sicherung gibt es nicht (sie würde die Geheimnisse behalten).
Datenbanken (atuin, nushell history.sqlite3) fasst das Modul nicht an."""
import os
import re
import tempfile
from dataclasses import dataclass, field

from . import external
from .i18n import tr
from .sources import unmetafy
from .tips import LEFTOVER, mask

TIMESTAMP = re.compile(rb"#\d{9,11}")
ZSH_HEAD = re.compile(rb": *\d+:\d+;")
SHELLS = {"bash", "zsh", "fish"}


@dataclass
class Job:
    path: str
    family: str
    kind: str                   # "lines" oder "delete"
    remove: int = 0             # Einträge mit Geheimnis (bei "delete": alle Einträge der Kopie)
    keep: int = 0
    secrets: int = 0
    shown: list = field(default_factory=list)       # verdeckte Zeilen zum Ansehen
    chosen: bool = True
    note: str = ""              # nicht bereinigbar: warum


def _lines(raw):
    """Zeilen samt Zeilenende; die letzte kann ohne enden."""
    parts = raw.split(b"\n")
    out = [p + b"\n" for p in parts[:-1]]
    if parts[-1]:
        out.append(parts[-1])
    return out


def records(family, raw):
    """[(Rohbytes, Text)] in Dateireihenfolge; zusammengesetzt ergeben die Rohbytes die Datei.

    Text ist der Befehl, in dem nach Geheimnissen gesucht wird; leer für Zeilen, die nie gelöscht werden."""
    lines = _lines(raw)
    out = []
    if family == "bash":
        cur = None
        for line in lines:
            if TIMESTAMP.fullmatch(line.rstrip(b"\n")):
                cur = [line, []]
                out.append(cur)
            elif cur is not None:
                cur[1].append(line)
            else:
                out.append([b"", [line]])        # ohne Zeitstempel: jede Zeile ein Eintrag
        return [(head + b"".join(body), b"".join(body).decode("utf-8", "replace")) for head, body in out]
    if family == "zsh":
        cur = []
        for line in lines:
            cur.append(line)
            if line.rstrip(b"\n").endswith(b"\\"):
                continue
            out.append(cur)
            cur = []
        if cur:
            out.append(cur)
        return [(b"".join(r), unmetafy(ZSH_HEAD.sub(b"", b"".join(r), count=1)).decode("utf-8", "replace")) for r in out]
    if family == "fish":
        head = []
        for line in lines:
            if line.startswith(b"- cmd: "):
                out.append([line])
            elif out:
                out[-1].append(line)
            else:
                head.append(line)
        result = [(b"".join(head), "")] if head else []
        return result + [(b"".join(r), r[0].decode("utf-8", "replace")) for r in out]
    return [(line, line.decode("utf-8", "replace")) for line in lines]


def _finds(items):
    """{Text: (verdeckt, Wert)} für alle Texte mit Geheimnis, auch nach gitleaks."""
    texts = [t for t in dict.fromkeys(items) if t.strip()]
    extra = external.gitleaks(texts)
    found = {}
    for text in texts:
        hit = mask(text, extra.get(text, (None, None))[1])
        if hit:
            found[text] = hit
    return found


def _read(path):
    with open(os.path.realpath(path), "rb") as fh:
        return fh.read()


def plan(sources, env=None):
    """Aufträge aus den geladenen Quellen: Zeilen entfernen, Kopien löschen, Datenbanken melden."""
    env = os.environ if env is None else env
    chosen_file = os.path.realpath(env["HISTFILE"]) if env.get("HISTFILE") else None
    table = []
    for src in sources:
        base = os.path.basename(src.path)
        db = src.family == "atuin" or src.path.endswith(".sqlite3")
        copy = bool(LEFTOVER.fullmatch(base)) and os.path.realpath(src.path) != chosen_file
        recs = []
        if not db and src.family in SHELLS | {"nu"}:
            try:
                recs = records(src.family, _read(src.path))
            except OSError:
                continue
        table.append((src, db, copy, recs))
    found = _finds(t for _, _, _, recs in table for _, t in recs)
    jobs = []
    for src, db, copy, recs in table:
        hits = [found[t] for _, t in recs if t in found]
        if db:
            if src.events and any(mask(e.cmd) for e in src.events):
                jobs.append(Job(src.path, src.family, "lines", secrets=sum(bool(mask(e.cmd)) for e in src.events),
                                chosen=False, note=tr("Datenbank, dort mit dem Programm selbst löschen")))
            continue
        if copy:
            jobs.append(Job(src.path, src.family, "delete", remove=len(src.events), secrets=len(hits),
                            shown=[h[0] for h in hits], chosen=bool(hits)))
        elif hits:
            total = sum(1 for _, t in recs if t.strip())
            jobs.append(Job(src.path, src.family, "lines", remove=len(hits), keep=total - len(hits), secrets=len(hits),
                            shown=[h[0] for h in hits]))
    return jobs


def _write(path, data):
    """Atomar und mit den Rechten der alten Datei, mindestens nur für den Besitzer."""
    target = os.path.realpath(path)
    os.stat(target)       # fehlt die Datei, bricht es hier ab
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(target), prefix=".histreel-")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, target)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def apply(job):
    """Führt einen Auftrag aus, liest die Datei dafür neu. (entfernt, behalten); Löschen zählt alle Einträge als entfernt."""
    if job.kind == "delete":
        os.unlink(job.path)
        return job.remove, 0
    recs = records(job.family, _read(job.path))
    found = _finds(t for _, t in recs)
    kept = [raw for raw, t in recs if t not in found]
    removed = sum(1 for _, t in recs if t in found)
    if removed:
        _write(job.path, b"".join(kept))
    return removed, sum(1 for _, t in recs if t not in found and t.strip())


def other_shells(env=None):
    """Wie viele andere Shells des Benutzers laufen; die Vorfahren dieses Prozesses zählen nicht mit."""
    uid, mine = os.getuid(), set()
    pid = os.getpid()
    while pid > 1:
        mine.add(pid)
        try:
            with open(f"/proc/{pid}/stat", "rb") as fh:
                pid = int(fh.read().rsplit(b")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
    count = 0
    for entry in os.listdir("/proc") if os.path.isdir("/proc") else []:
        if not entry.isdigit() or int(entry) in mine:
            continue
        try:
            if os.stat(f"/proc/{entry}").st_uid != uid:
                continue
            with open(f"/proc/{entry}/comm") as fh:
                name = fh.read().strip().lstrip("-")
        except OSError:
            continue
        count += name in SHELLS
    return count


def own_shell(env=None):
    """Name der Shell, aus der Histreel gestartet wurde, soweit aus $SHELL erkennbar."""
    env = os.environ if env is None else env
    return os.path.basename(env.get("SHELL", ""))
