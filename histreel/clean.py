"""Sortiert maschinelle Einträge und Importe aus und entfernt Kopien."""
import os
from collections import Counter
from dataclasses import dataclass

from .claude import AFTER, BEFORE

BURST = 40      # mehr Einträge einer Datei in derselben Minute = nicht getippt
SAME = 2        # Sekunden, in denen zwei Shell-Arten dasselbe Ereignis meinen


@dataclass
class Cleaned:
    timed: list         # [(ts, cmd)], sortiert, ohne Kopien
    archive: Counter    # cmd -> Anzahl, ohne belastbare Zeit
    stats: list         # je Quelle: family, path, entries, timed, machine, claude, burst, undated, error

    def families(self):
        """Shell-Arten, die datierte Ereignisse beitragen."""
        return sorted({s["family"] for s in self.stats if s["timed"]})

    def used(self):
        """Shell-Arten, die überhaupt Einträge haben, auch ohne Datum."""
        return sorted({s["family"] for s in self.stats if s["entries"]})

    def dated(self):
        """Shell-Arten, deren jüngster Eintrag ein Datum hat; bei mehreren Dateien zählt die zuletzt geschriebene."""
        newest = {}
        for s in self.stats:
            if s["entries"]:
                try:
                    at = os.path.getmtime(s["path"])
                except OSError:
                    at = 0
                if at >= newest.get(s["family"], (0, False))[0]:
                    newest[s["family"]] = (at, s["last_dated"])
        return {family for family, (_, yes) in newest.items() if yes}


def is_machine(cmd):
    """Zeilen, die eine Terminal-Einbindung oder ein Agent geschrieben hat."""
    return cmd.startswith(":; ") or "/tmp/claude-" in cmd


def from_claude(events, runs):
    """Trennt ab, was Claude ins Terminal geschickt hat: (übrige, Anzahl). Jeder Aufruf zählt einmal."""
    rest, used = [], set()
    for e in events:
        times = runs.get(e.cmd, ()) if e.ts else ()
        hit = next(((e.cmd, i) for i, t in enumerate(times)
                    if -BEFORE <= e.ts - t <= AFTER and (e.cmd, i) not in used), None)
        if hit:
            used.add(hit)
        else:
            rest.append(e)
    return rest, len(events) - len(rest)


def clean(sources, runs=None):
    stats, archive = [], Counter()
    families = {}       # family -> Counter((ts, cmd)), Kopien zählen einmal
    for src in sources:
        human = [e for e in src.events if not is_machine(e.cmd)]
        human, claude = from_claude(human, runs or {})
        per_minute = Counter(e.ts // 60 for e in human if e.ts)
        timed, undated, burst = Counter(), Counter(), 0
        for e in human:
            if e.ts and per_minute[e.ts // 60] <= BURST:
                timed[(e.ts, e.cmd)] += 1
            else:
                burst += bool(e.ts) or e.imported
                undated[e.cmd] += 1
        stats.append({"family": src.family, "path": src.path, "entries": len(src.events),
                      "timed": sum(timed.values()), "machine": len(src.events) - len(human) - claude, "claude": claude,
                      "burst": burst, "undated": len(human) - sum(timed.values()) - burst,
                      "error": src.error, "last_dated": bool(src.events and src.events[-1].ts)})
        fam = families.setdefault(src.family, Counter())
        for key, n in timed.items():
            fam[key] = max(fam[key], n)
        for cmd, n in undated.items():
            archive[cmd] = max(archive[cmd], n)

    # Über Shell-Arten hinweg: atuin und bash schreiben dasselbe doppelt mit.
    # Jedes vorhandene Ereignis deckt höchstens eines der neuen Familie ab.
    merged = {}         # cmd -> Liste von Zeiten
    for fam in families.values():
        fresh = {}
        for (ts, cmd), n in fam.items():
            fresh.setdefault(cmd, []).extend([ts] * n)
        for cmd, times in fresh.items():
            have = sorted(merged.get(cmd, []))
            used = 0
            for ts in sorted(times):
                while used < len(have) and have[used] < ts - SAME:
                    used += 1
                if used < len(have) and have[used] <= ts + SAME:
                    used += 1
                else:
                    merged.setdefault(cmd, []).append(ts)
    timed = sorted((ts, cmd) for cmd, times in merged.items() for ts in times)
    return Cleaned(timed, archive, stats)
