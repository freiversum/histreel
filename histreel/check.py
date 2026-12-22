"""Bleibt die History erhalten? Liest ~/.bashrc und ~/.zshrc und schlägt
Änderungen als Diff vor. Geschrieben wird nur durch write_rc, auf Befehl und mit Sicherung."""
import difflib
import os
import re
import shlex
import shutil
import tempfile

from .i18n import tr
from .story import HISTORY_TIPS

RC = {"bash": ".bashrc", "zsh": ".zshrc"}
ASSIGN = re.compile(r"^(\s*)((?:export\s+)?)(HISTSIZE|HISTFILESIZE|HISTTIMEFORMAT|HISTCONTROL|SAVEHIST)=(.*)$")
REFERENCE = re.compile(r"\$\{?(\w+)\}?")
YEARS_WANTED = 2


def read(text):
    """(Werte, Zeilennummern, Optionen); die letzte Zuweisung gilt."""
    values, where, options = {}, {}, {}
    for i, line in enumerate(text.splitlines()):
        m = ASSIGN.match(line)
        if m:
            try:
                words = shlex.split(m[4], comments=True)
            except ValueError:
                words = []
            values[m[3]] = REFERENCE.sub(lambda r: values.get(r[1], ""), words[0] if words else "")
            where[m[3]] = i
            continue
        words = line.split("#")[0].split()
        if words[:1] == ["shopt"] and "histappend" in words:
            options["histappend"] = "-u" not in words
        if words[:1] in (["setopt"], ["unsetopt"]):
            for word in words[1:]:
                options[word.lower().replace("_", "")] = words[0] == "setopt"
    return values, where, options


def reach(value, per_day):
    """Für wie viele Tage reicht das Limit? None = unbegrenzt."""
    n = int(value) if re.fullmatch(r"-?\d+", value or "") else 500
    if n < 0 or not per_day:
        return None
    return round(n / per_day)


def duration(days):
    if days < 60:
        return tr("{n} Tage", n=days)
    if days < 700:
        return tr("{n} Monate", n=round(days / 30.4))
    return tr("{n} Jahre", n=round(days / 365))


def check(shell, text, per_day):
    """([(in Ordnung?, Satz)], Diff-Text) für eine rc-Datei."""
    findings, old, new = proposal(shell, text, per_day)
    name = RC[shell]
    return findings, "\n".join(difflib.unified_diff(old, new, f"a/{name}", f"b/{name}", lineterm="", n=1))


def proposal(shell, text, per_day):
    """([(in Ordnung?, Satz)], alte Zeilen, neue Zeilen) für eine rc-Datei."""
    values, where, options = read(text)
    findings, changes = [], {}
    tips = dict(t.split("=") for t in HISTORY_TIPS[shell])

    def say(ok, sentence, key=None, line=None):
        findings.append((ok, sentence))
        if not ok and key:
            changes[key] = line

    if shell == "bash":
        stamped = "HISTTIMEFORMAT" in values
        say(stamped, tr("Zeitstempel aktiv (HISTTIMEFORMAT)") if stamped else tr("Ohne HISTTIMEFORMAT hat kein Befehl ein Datum"),
            "HISTTIMEFORMAT", 'HISTTIMEFORMAT="%F %T "')
        appends = options.get("histappend", False)
        say(appends, tr("histappend aktiv") if appends else tr("Ohne histappend überschreiben sich Terminals gegenseitig"),
            "histappend", "shopt -s histappend")
        control = values.get("HISTCONTROL", "")
        spaced = "ignorespace" in control or "ignoreboth" in control
        say(spaced, tr("Befehle mit Leerzeichen davor bleiben aus der History (HISTCONTROL)") if spaced
            else tr("Ohne HISTCONTROL=ignoreboth landet auch ein Befehl mit Passwort in der History"),
            "HISTCONTROL", "HISTCONTROL=ignoreboth")
    else:
        stamped = options.get("extendedhistory", False) or options.get("sharehistory", False)
        say(stamped, tr("Zeitstempel aktiv") if stamped else tr("Ohne EXTENDED_HISTORY hat kein Befehl ein Datum"),
            "extendedhistory", "setopt EXTENDED_HISTORY")
        appends = options.get("incappendhistory", False) or options.get("sharehistory", False)
        say(appends, tr("Befehle werden sofort geschrieben") if appends else tr("Ohne INC_APPEND_HISTORY geht beim Absturz viel verloren"),
            "incappendhistory", "setopt INC_APPEND_HISTORY")
    for key, wanted in tips.items():
        value = values.get(key)
        if value is None and key == "HISTFILESIZE":
            value = values.get("HISTSIZE")
        days = reach(value, per_day)
        shown = value if value is not None else tr("nicht gesetzt")
        if days is None:
            say(True, tr("{key} {value}: reicht", key=key, value=shown))
        else:
            say(days >= YEARS_WANTED * 365, tr("{key} {value}: reicht bei deinem Tempo etwa {duration}", key=key, value=shown, duration=duration(days)),
                key, f"{key}={wanted}")

    old = text.splitlines()
    new = list(old)
    missing = []
    for key, line in changes.items():
        if key in where:
            m = ASSIGN.match(old[where[key]])
            comment = re.search(r"""\s+#[^"']*$""", m[4])      # Kommentar am Ende bleibt
            new[where[key]] = m[1] + m[2] + line + (comment[0] if comment else "")
        else:
            missing.append(line)
    if missing:
        new += ["", tr("# History behalten (histreel check)"), *missing]
    return findings, old, new


def write_rc(home, shell, per_day):
    """Schreibt den Vorschlag in die rc-Datei, die alte bleibt als <Name>.histreel-bak.

    (Pfad, Sicherung) oder None, wenn nichts zu ändern ist."""
    path = os.path.realpath(os.path.join(home, RC[shell]))
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except FileNotFoundError:
        text = ""
    _, old, new = proposal(shell, text, per_day)
    if old == new:
        return None
    backup = path + ".histreel-bak"
    if os.path.exists(path):
        shutil.copy2(path, backup)
    else:
        backup = None
    mode = os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o644
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".histreel-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("\n".join(new) + "\n")
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return path, backup


def inspect(home, shells, per_day):
    """[(rc-Datei, Befunde, Diff)] für die genutzten Shells."""
    out = []
    for shell in shells:
        if shell not in RC:
            continue
        try:
            with open(os.path.join(home, RC[shell]), encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except FileNotFoundError:
            text = ""
        except OSError:
            continue
        out.append((RC[shell], *check(shell, text, per_day)))
    return out


def pace(cleaned, window=30):
    """Befehle je Kalendertag in den letzten Wochen. Ältere Einträge (etwa aus
    einer früher genutzten Shell) würden das Tempo kleinrechnen."""
    if not cleaned.timed:
        return 0
    end = cleaned.timed[-1][0]
    recent = [ts for ts, _ in cleaned.timed if ts > end - window * 86400]
    return len(recent) / max(1.0, (end - recent[0]) / 86400)
