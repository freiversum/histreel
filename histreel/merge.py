"""Fakten mehrerer Rechner zusammenführen.

`histreel facts` legt unter „merge“ alles ab, was dafür nötig ist: vollständige
Zählungen, Tage, Commit-Prüfsummen und welche Namen als eigene gelten. Diese
Dateien sind privat.
"""
from collections import Counter

from .facts import SCHEMA, derive
from .i18n import tr

PLAIN = ("sudo", "pipes", "characters", "archive_commands", "unknown", "unknown_calls")
COUNTERS = ("counts", "archive", "follows", "subcommands", "per_day")


class MergeError(ValueError):
    pass


def added(dicts):
    """Zähler addieren, die Reihenfolge des ersten Auftretens bleibt."""
    total = {}
    for d in dicts:
        for key, n in d.items():
            total[key] = total.get(key, 0) + n
    return total


def summed(parts, keys):
    """Zahlen aus Paketlog, Journal und Flatpak; None, wenn keiner welche hat."""
    parts = [p for p in parts if p]
    if not parts:
        return None
    out = {key: (max if key == "longest_hours" else sum)([p.get(key, 0) for p in parts]) for key in keys}
    out["since"] = min(p["since"] for p in parts)
    return out


def combine(files):
    """Aus mehreren Faktendateien eine vollständige (der Block unter „merge“)."""
    blocks = []
    for name, data in files:
        if not isinstance(data, dict) or data.get("schema") != SCHEMA or "merge" not in data:
            raise MergeError(tr("{file}: keine Faktendatei von diesem Histreel (histreel facts -o).", file=name))
        blocks.append(data["merge"])
    if len({b["year"] for b in blocks}) > 1:
        raise MergeError(tr("Die Dateien gelten für verschiedene Jahre."))
    machines = [m for b in blocks for m in b["machines"]]
    twice = [host for host, n in Counter(m["host"] for m in machines).items() if n > 1]
    if twice:
        raise MergeError(tr("Rechner doppelt dabei: {hosts}", hosts=", ".join(twice)))

    full = {"year": blocks[0]["year"], "machines": machines}
    for key in PLAIN:
        full[key] = sum(b[key] for b in blocks)
    for key in COUNTERS:
        full[key] = added(b[key] for b in blocks)
    full["years"] = added(b["years"] for b in blocks)
    full["longest"] = max(b["longest"] for b in blocks)
    full["heat"] = [[sum(b["heat"][d][h] for b in blocks) for h in range(24)] for d in range(7)]
    full["shells"] = sorted({s for b in blocks for s in b["shells"]})
    # Eigen ist ein Name, sobald ihn ein Rechner für eigen hält
    own = {n for b in blocks for n in b["own"]}
    full["own"] = sorted(own)
    full["habits"] = added(b.get("habits", {}) for b in blocks)
    full["previous"] = {"per_day": added(b["previous"]["per_day"] for b in blocks),
                        "counts": added(b["previous"]["counts"] for b in blocks)}
    logs = [b["packages"] for b in blocks]
    full["packages"] = summed(logs, ("installed", "upgraded", "removed"))
    if full["packages"]:
        full["packages"]["source"] = " + ".join(sorted({p["source"] for p in logs if p and "source" in p}))
    full["boots"] = summed([b["boots"] for b in blocks], ("boots", "longest_hours"))
    full["flatpak"] = summed([b["flatpak"] for b in blocks], ("installed", "updated", "removed", "runtimes"))
    gits = [b["git"] for b in blocks if b["git"]]
    full["git"] = None
    if gits:
        ids = {}
        for g in gits:
            ids.update(g["ids"])        # derselbe Commit auf zwei Rechnern zählt einmal
        full["git"] = {"since": min(g["since"] for g in gits), "ids": ids, "repos": None}
    return full


def merge(files):
    """[(Dateiname, Inhalt)] -> Fakten samt „merge“-Block."""
    full = combine(files)
    return {**derive(full), "merge": full}
