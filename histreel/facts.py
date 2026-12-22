"""Verdichtet bereinigte Ereignisse zu Fakten (JSON-fähig).

In den Fakten stehen nur Zahlen, Programmnamen und bekannte Unterbefehle.
"""
import datetime as dt
import re
import shutil
from collections import Counter

from .commands import programs
from .tips import habits, installed_better

SCHEMA = 2
MIN_COMPARE_DAYS = 20      # ab so vielen Tagen je Jahr wird mit dem Vorjahr verglichen
MIN_UNKNOWN = 3     # unbekannte Namen erst ab so vielen Aufrufen nennen
BUILTINS = {"cd", "exit", "echo", "export", "source", "alias", "history", "shopt", "set", "unset",
            "read", "pwd", "type", "jobs", "fg", "bg", "kill", "logout", "eval", "printf", "test", "ls"}
# Nur diese Unterbefehle und Schalter dürfen in die Fakten
SUBCOMMANDS = {
    "pacman": r"-[A-Z][a-z]*", "yay": r"-[A-Z][a-z]*", "paru": r"-[A-Z][a-z]*",
    "git": r"(add|bisect|branch|checkout|cherry-pick|clone|commit|diff|fetch|init|log|merge|pull|push|rebase|reset|restore|show|stash|status|switch|tag|worktree)",
    "systemctl": r"(start|stop|restart|status|enable|disable|reload|daemon-reload)",
    "apt": r"(install|remove|purge|update|upgrade|search|show|autoremove|list)",
    "dnf": r"(install|remove|update|upgrade|search|info|list)",
    "flatpak": r"(install|uninstall|update|run|list|search|info)",
    "docker": r"(build|compose|exec|images|logs|ps|pull|push|rm|rmi|run|start|stop)",
    "podman": r"(build|compose|exec|images|logs|ps|pull|push|rm|rmi|run|start|stop)",
    "cargo": r"(add|build|check|clippy|fmt|run|test|update)",
}


# Wofür ein Programm steht: Grundlage für den "Typ"
GROUPS = {
    "packages": "pacman yay paru apt apt-get dnf zypper flatpak snap makepkg emerge nix apt apt-get dpkg dnf yum rpm zypper",
    "remote": "ssh scp sftp rsync mosh ssh-copy-id ssh-keygen xfreerdp3 xfreerdp",
    "build": "make cargo meson ninja npm pnpm yarn python python3 gcc pytest cmake node go",
    "git": "git gh glab tig lazygit",
    "files": "cd ls mv cp rm mkdir find tar zip unzip du df ln chmod chown",
    "containers": "docker podman kubectl docker-compose distrobox virsh",
    "editors": "vim nvim vi nano joe emacs micro hx gedit",
}
CLASSIC = set("ifconfig netstat vi vim nano joe less cat grep find top du locate wget gedit".split())
MODERN = set("ip ss nvim micro bat rg fd btop dust eza zoxide curl gnome-text-editor hx".split())


def subcommand(cmd):
    words = [w for w in cmd.split() if w not in ("sudo", "doas")]
    if len(words) > 1 and words[0] in SUBCOMMANDS:
        for word in words[1:3]:
            if re.fullmatch(SUBCOMMANDS[words[0]], word):
                return f"{words[0]} {word}"
    return None


def collect(cleaned, year, which=shutil.which, packages=None, git=None, boots=None, flatpak=None, host=None,
            zoxide=False, tumbleweed=False, tools=None):
    """Alles, was ein Rechner beiträgt, vollständig genug zum Zusammenführen.

    Die Zählungen enthalten nur erkannte Programme: Ein vertipptes Passwort ist
    ein „Befehl“, Unbekanntes zählt deshalb nur, wenn es oft vorkommt.
    """
    from .privacy import is_public

    every = [(dt.datetime.fromtimestamp(ts), cmd) for ts, cmd in cleaned.timed]
    years = Counter(d.year for d, _ in every)
    now = [(d, c) for d, c in every if d.year == year]
    before = [(d, c) for d, c in every if d.year == year - 1]

    parsed = [(d, c, programs(c)) for d, c in now]
    count = Counter(x for _, _, p in parsed for x in p)
    archive = Counter()
    for cmd, n in cleaned.archive.items():
        for x in programs(cmd):
            archive[x] += n
    old = Counter(x for _, c in before for x in programs(c))

    seen = count + archive + old
    listed = BUILTINS | CLASSIC | MODERN | {n for names in GROUPS.values() for n in names.split()}
    known = {x for x in seen if x in listed or seen[x] >= MIN_UNKNOWN or which(x)}

    def only_known(counter):
        return {k: v for k, v in counter.items() if k in known}

    heat = [[0] * 24 for _ in range(7)]
    for d, _ in now:
        heat[d.weekday()][d.hour] += 1
    follow = Counter()
    for (d1, _, a), (d2, _, b) in zip(parsed, parsed[1:]):
        if a and b and (d2 - d1).total_seconds() < 600 and a[-1] != b[0] and {a[-1], b[0]} <= known:
            follow[f"{a[-1]} → {b[0]}"] += 1

    def per_day(rows):
        return {d.isoformat(): n for d, n in sorted(Counter(d.date() for d, _ in rows).items())}

    full = {
        "year": year,
        "years": {str(y): n for y, n in sorted(years.items())},
        "per_day": per_day(now),
        "counts": only_known(count),
        "unknown": sum(n not in known for n in count),             # nur Anzahl, keine Wörter
        "unknown_calls": sum(k for n, k in count.items() if n not in known),
        "archive": only_known(archive),
        "archive_commands": sum(cleaned.archive.values()),
        "follows": dict(follow),
        "subcommands": dict(Counter(filter(None, (subcommand(c) for _, c in now)))),
        "own": sorted(n for n in known if not is_public(n, which)),
        "heat": heat,
        "sudo": sum(c.startswith(("sudo ", "doas ")) for _, c in now),
        "pipes": sum(len(re.findall(r"(?<!\|)\|(?!\|)", re.sub(r"'[^']*'|\"[^\"]*\"", "_", c))) > 0 for _, c in now),
        "characters": sum(len(c) for _, c in now),
        "longest": max((len(c) for _, c in now), default=0),
        "shells": cleaned.families(),
        "previous": {"per_day": per_day(before), "counts": only_known(old)},
        "packages": packages,
        "boots": boots,
        "flatpak": flatpak,
        "git": git,
        "habits": habits([c for _, c in now], zoxide, tumbleweed, installed_better() if tools is None else tools),
    }
    group = max(GROUPS, key=lambda g: sum(count[n] for n in GROUPS[g].split()))
    size, calls = sum(count[n] for n in GROUPS[group].split()), sum(count.values())
    full["machines"] = [{"host": host, "commands": len(now), "calls": calls, "group": group, "group_calls": size}]
    return full


def derive(full):
    """Die Fakten, aus denen Seiten und TUI entstehen."""
    year, count, per_day = full["year"], Counter(full["counts"]), full["per_day"]

    def top(counter, n):
        return [[k, v] for k, v in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))][:n]

    best = min(per_day.items(), key=lambda kv: (-kv[1], kv[0])) if per_day else None
    git = full["git"]
    if git and "ids" in git:
        git = {"since": git["since"], "commits": len(git["ids"]), "with_agent": sum(git["ids"].values()),
               "repos": git["repos"]}

    previous = None
    old_days = full["previous"]["per_day"]
    if len(old_days) >= MIN_COMPARE_DAYS and len(per_day) >= MIN_COMPARE_DAYS:
        old = Counter(full["previous"]["counts"])
        names = sorted(set(count) | set(old), key=lambda n: (-max(count[n], old[n]), n))[:4]
        previous = {"year": year - 1, "days": len(old_days), "commands": sum(old_days.values()),
                    "rows": [[n, old[n], count[n]] for n in names]}

    return {
        "schema": SCHEMA,
        "year": year,
        "years": full["years"],
        "commands": sum(per_day.values()),
        "days": len(per_day),
        "first": min(per_day) if per_day else None,
        "last": max(per_day) if per_day else None,
        "programs": len(full["counts"]) + full["unknown"],
        "top": top(count, 12),
        "groups": {g: sum(count[n] for n in names.split()) for g, names in GROUPS.items()},
        "calls": sum(count.values()) + full["unknown_calls"],
        "classic": sum(count[n] for n in CLASSIC),
        "modern": sum(count[n] for n in MODERN),
        "sudo": full["sudo"],
        "pipes": full["pipes"],
        "characters": full["characters"],
        "longest": full["longest"],
        "record_day": [best[0], best[1]] if best else None,
        "heat": full["heat"],
        "per_day": dict(sorted(per_day.items())),
        "follows": [[k, v] for k, v in Counter(full["follows"]).most_common(8)],
        "subcommands": [[k, v] for k, v in Counter(full["subcommands"]).most_common(10)],
        "packages": full["packages"],
        "boots": full["boots"],
        "flatpak": full["flatpak"],
        "git": git,
        "habits": full.get("habits") or {},
        "shells": full["shells"],
        "archive": {"commands": full["archive_commands"], "top": top(Counter(full["archive"]), 10)},
        "own": full["own"],
        "previous": previous,
        "machines": full["machines"] if len(full["machines"]) > 1 else None,
    }


def build(cleaned, year, which=shutil.which, **sources):
    return derive(collect(cleaned, year, which, **sources))
