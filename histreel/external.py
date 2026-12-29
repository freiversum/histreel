"""Optionale Programme: gitleaks findet weitere Geheimnisse, tealdeer liefert Beispiele.

Beide werden nur aufgerufen, wenn sie installiert sind. Fehlt eines oder geht
etwas schief, bleibt alles wie ohne. Befehle gehen nur über die Standardeingabe
an gitleaks, nie in Argumente oder Dateien; Histreel holt nichts aus dem Netz.
"""
import json
import re
import shutil
import subprocess
from collections import Counter

from . import i18n
from .commands import programs
from .i18n import tr

find = shutil.which     # in Tests ersetzt
GENERIC = re.compile(r"\b(?:sub_?command|unterbefehl)\b", re.I)    # Muster ohne Aussage
TRIVIAL = {"--help", "--version", "-h", "-V", "help", "version"}
PUBLIC = re.compile(r"signing[_-]?key", re.I)    # ein Fingerabdruck ist kein Geheimnis, gitleaks meint doch
DUMMY = re.compile(r"[<{}]|xxx|\.\.\.|token|secret|dein|your", re.I)
WIDTH = 72              # längere Befehle passen nicht bei 80 Spalten in den Kasten
PLACEHOLDER = re.compile(r"\{\{(.*?)\}\}")


def _run(args, text=None, timeout=10):
    """Ausgabe eines Programms, None bei jedem Fehler."""
    try:
        done = subprocess.run(args, input=text, capture_output=True, encoding="utf-8", errors="replace",
                              timeout=timeout, cwd="/")     # keine .gitleaks.toml aus dem Projekt
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


# ---- gitleaks ---------------------------------------------------------------

def is_dummy(value):
    """Platzhalter aus einer Anleitung, etwa YOUR_TOKEN: keine Ziffer und ein verräterisches Wort."""
    return bool(DUMMY.search(value)) and not any(c.isdigit() for c in value)


def gitleaks(commands):
    """{Befehl: (Regel, Werte)} für alle Befehle, in denen gitleaks ein Geheimnis sieht."""
    exe = find("gitleaks")
    commands = list(dict.fromkeys(commands))
    if not exe or not commands:
        return {}
    # die Versionsnummer fehlt in den Distributionspaketen, deshalb nach dem Unterbefehl sehen
    mode = ["stdin"] if re.search(r"^\s+stdin\s", _run([exe, "--help"]) or "", re.M) else ["detect", "--pipe"]
    out = _run([exe, *mode, "--no-banner", "--log-level", "error", "--exit-code", "0", "-f", "json", "-r", "/dev/stdout"],
               "\n".join(c.replace("\n", " ") for c in commands) + "\n", timeout=30)
    try:
        hits = [(str(h["Secret"]), str(h["RuleID"])) for h in json.loads(out or "[]")]
    except (ValueError, KeyError, TypeError):
        return {}
    # über den Wert zuordnen: die Zeilennummern zählen je nach Version verschieden
    found = {}
    for secret, rule in dict.fromkeys(hits):
        for c in commands if len(secret) >= 8 and not is_dummy(secret) else []:
            if secret in c and not PUBLIC.search(c):        # mehrere Werte trennt ein Zeilenumbruch
                found[c] = (rule, f"{found[c][1]}\n{secret}" if c in found else secret)
    return found


# ---- tealdeer ---------------------------------------------------------------

def tealdeer():
    """Pfad zu tealdeer. Andere Programme namens tldr haben andere Schalter."""
    exe = find("tldr")
    return exe if exe and (_run([exe, "--version"]) or "").startswith("tealdeer") else None


def page(exe, name):
    languages = ("de", "en") if i18n.LANG == "de" else ("en",)
    for language in languages:
        out = _run([exe, "--no-auto-update", "--raw", "--language", language, name])
        if out:
            return out
    return None


def _option(inner):
    return inner.startswith("[") and "|" in inner


def parse(text):
    """(Beschreibung, Befehl, fester Teil ohne Platzhalter) je Beispiel einer tldr-Seite."""
    out, about = [], ""
    for line in text.splitlines():
        if line.startswith("- "):
            about = re.sub(r"\[(\w+)\]", r"\1", line[2:].rstrip(":").strip()).replace("`", "")     # [c]reate
            about = about[:1].upper() + about[1:]
        elif len(line) > 2 and line[0] == line[-1] == "`" and about:
            # {{[-s|--long]}} wird zu -s, {{pfad}} zu pfad
            body = PLACEHOLDER.sub(lambda m: m[1][1:].split("|")[0] if _option(m[1]) else m[0], line[1:-1])
            out.append((about, PLACEHOLDER.sub(r"\1", body), PLACEHOLDER.sub("", body)))
            about = ""
    return out


def is_new(literal, name, used):
    """Zeigt das Beispiel einen Schalter oder Unterbefehl, der noch nie getippt wurde?"""
    words = literal.split()
    if name not in words:
        return False
    rest = words[words.index(name) + 1:]
    telling = [w for w in rest if w.startswith("-")]
    if rest and re.fullmatch(r"[a-z][a-z-]+", rest[0]):
        telling.append(rest[0])
    return any(w not in used and w not in TRIVIAL for w in telling)


def examples(commands, typed=(), limit=3, each=2):
    """[(Programm, [(Beschreibung, Befehl)])] zu den häufigsten in commands.

    Was in commands oder typed schon vorkam, gilt als benutzt."""
    exe = tealdeer()
    if not exe:
        return []
    count, used = Counter(), {}
    for command in commands:
        count.update(programs(command))         # gezählt wie in der Liste im Pult
    for command in [*commands, *typed]:
        for name in programs(command):
            used.setdefault(name, set()).update(command.split())
    out = []
    for name, _ in count.most_common(15):
        if not re.fullmatch(r"[a-z0-9][\w.+-]*", name):
            continue
        text = page(exe, name)
        new = [(about, command) for about, command, literal in parse(text or "")
               if "{" not in command and not GENERIC.search(command) and len(command) <= WIDTH - 2 and is_new(literal, name, used[name])]
        if new:
            out.append((name, new[:each]))
        if len(out) == limit:
            break
    return out


def example_rows(found):
    """Zeilen für den Tipp-Kasten."""
    rows = []
    for name, pairs in found:
        rows.append((tr("{name}: Beispiele, die dir neu sind", name=name), [
            line for about, command in pairs for line in (about, "$ " + command)]))
    return rows
