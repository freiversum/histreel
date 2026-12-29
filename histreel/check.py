"""Bleibt die History erhalten? Liest ~/.bashrc und ~/.zshrc und schlägt
Änderungen als Diff vor. Geschrieben wird nur durch write_rc, auf Befehl und mit Sicherung."""
import difflib
import os
import re
import shutil
import tempfile

from .i18n import tr
from .shellrc import ASSIGN, RC, rc_path, read, text
from .story import HISTORY_TIPS

YEARS_WANTED = 2
KEEP_DUPLICATES = "unsetopt HIST_IGNORE_ALL_DUPS"
PLENTY = 100_000       # Einträge, die ohne bekanntes Tempo als reichlich gelten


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


def shells(cleaned, home):
    """Zu prüfende Shells: alle mit datierten Befehlen, dazu die ohne Datum, wenn sie eingerichtet sind."""
    dated = cleaned.families()
    undated = [s for s in cleaned.used() if s not in dated and s in RC]
    return dated + [s for s in undated if not dated or os.path.exists(rc_path(home, s))]


def undated_help(cleaned, home):
    """Warum es keine datierten Befehle gibt und welche Zeile das ändert."""
    lines = {"zsh": "setopt EXTENDED_HISTORY", "bash": 'HISTTIMEFORMAT="%F %T "'}
    out = []
    for shell in cleaned.used():
        if shell in lines and shell not in cleaned.families():
            out.append(tr("{shell} speichert von sich aus kein Datum. Diese Zeile in {rc} ändert das:", shell=shell, rc=f"~/{rc_name(home, shell)}") + f"\n\n    {lines[shell]}\n")
            if shell == "zsh" and read(text(rc_path(home, shell)))[2].get("histignorealldups"):
                out.append(tr("Dazu diese Zeile, sonst behält zsh jeden Befehl nur einmal und die Zahlen fallen zu klein aus:") + f"\n\n    {KEEP_DUPLICATES}\n")
    if out:
        out.append(tr("Gezählt wird ab dann, ältere Befehle bekommen kein Datum. 'histreel check' prüft den Rest."))
    return out


def check(shell, text, per_day, stamped=False):
    """([(in Ordnung?, Satz)], Diff-Text) für eine rc-Datei."""
    findings, old, new = proposal(shell, text, per_day, stamped)
    name = RC[shell]
    return findings, "\n".join(difflib.unified_diff(old, new, f"a/{name}", f"b/{name}", lineterm="", n=1))


def proposal(shell, text, per_day, dated=False):
    """([(in Ordnung?, Satz)], alte Zeilen, neue Zeilen) für eine rc-Datei.

    dated: Der jüngste Eintrag der History hat ein Datum. Dann ist es eingeschaltet, auch wenn es
    hier nicht steht (eingebundene Datei, /etc)."""
    values, where, options = read(text)
    findings, changes = [], {}
    tips = dict(t.split("=") for t in HISTORY_TIPS[shell])

    def say(ok, sentence, key=None, line=None):
        findings.append((ok, sentence))
        if not ok and key:
            changes[key] = line

    if shell == "bash":
        named = "HISTTIMEFORMAT" in values
        stamped = named or dated
        say(stamped, tr("Zeitstempel aktiv (HISTTIMEFORMAT)") if named else tr("Zeitstempel aktiv") if stamped else tr("Ohne HISTTIMEFORMAT hat kein Befehl ein Datum"),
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
        shared = options.get("sharehistory", False)
        stamped = shared or options.get("extendedhistory", dated)
        say(stamped, tr("Zeitstempel aktiv") if stamped else tr("Ohne EXTENDED_HISTORY hat kein Befehl ein Datum"),
            "extendedhistory", "setopt EXTENDED_HISTORY")
        appends = shared or options.get("incappendhistory", False) or options.get("incappendhistorytime", False)
        say(appends, tr("Befehle werden sofort geschrieben") if appends else tr("Ohne INC_APPEND_HISTORY geht beim Absturz viel verloren"),
            "incappendhistory", "setopt INC_APPEND_HISTORY")
        spaced = options.get("histignorespace", False)
        say(spaced, tr("Befehle mit Leerzeichen davor bleiben aus der History (HIST_IGNORE_SPACE)") if spaced
            else tr("Ohne HIST_IGNORE_SPACE landet auch ein Befehl mit Passwort in der History"),
            "histignorespace", "setopt HIST_IGNORE_SPACE")
        if options.get("histignorealldups"):
            say(False, tr("Mit HIST_IGNORE_ALL_DUPS bleibt jeder Befehl nur einmal stehen, die Zahlen fallen zu klein aus"),
                "histignorealldups", KEEP_DUPLICATES)
    for key, wanted in tips.items():
        value = values.get(key)
        if value is None and key == "HISTFILESIZE":
            value = values.get("HISTSIZE")
        days = reach(value, per_day)
        shown = value if value is not None else tr("nicht gesetzt")
        if not per_day and not re.fullmatch(r"-\d+", value or ""):
            enough = (value or "").isdigit() and int(value) >= PLENTY
            say(enough, tr("{key} {value}: dein Tempo ist ohne Datum unbekannt", key=key, value=shown), key, f"{key}={wanted}")
        elif days is None:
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


def write_rc(home, shell, per_day, dated=False):
    """Schreibt den Vorschlag in die rc-Datei, die alte bleibt als <Name>.histreel-bak.

    (Pfad, Sicherung) oder None, wenn nichts zu ändern ist."""
    path = os.path.realpath(rc_path(home, shell))
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except FileNotFoundError:
        text = ""
    _, old, new = proposal(shell, text, per_day, dated)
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


def rc_name(home, shell):
    return os.path.relpath(rc_path(home, shell), home)


def inspect(home, shells, per_day, dated=()):
    """[(rc-Datei, Befunde, Diff)] für die genutzten Shells; dated: Shells, deren jüngster Eintrag ein Datum hat."""
    out = []
    for shell in shells:
        if shell not in RC:
            continue
        try:
            with open(rc_path(home, shell), encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except FileNotFoundError:
            text = ""
        except OSError:
            continue
        out.append((rc_name(home, shell), *check(shell, text, per_day, shell in dated)))
    return out


def pace(cleaned, window=30):
    """Befehle je Kalendertag in den letzten Wochen. Ältere Einträge (etwa aus
    einer früher genutzten Shell) würden das Tempo kleinrechnen."""
    if not cleaned.timed:
        return 0
    end = cleaned.timed[-1][0]
    recent = [ts for ts, _ in cleaned.timed if ts > end - window * 86400]
    return len(recent) / max(1.0, (end - recent[0]) / 86400)
