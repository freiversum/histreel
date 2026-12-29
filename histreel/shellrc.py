"""Was die rc-Dateien von bash und zsh über die History sagen: Orte, Werte, Optionen.

Gelesen wird nur Text, ausgeführt nichts. Eingebundene Dateien bleiben außen vor,
Ausnahmen sind Oh My Zsh und die Vorgabe von Manjaro, deren History-Einstellungen bekannt sind."""
import os
import re
import shlex

RC = {"bash": ".bashrc", "zsh": ".zshrc"}
ASSIGN = re.compile(r"^(\s*)((?:export\s+)?)(HISTSIZE|HISTFILESIZE|HISTTIMEFORMAT|HISTCONTROL|SAVEHIST)=(.*)$")
PLACE = re.compile(r"^\s*(?:(?:export|typeset\s+-\w+)\s+)?(HISTFILE|ZDOTDIR|XDG_\w+)=(.*)$")
REFERENCE = re.compile(r"\$\{?(\w+)\}?")
VARIABLE = re.compile(r"\$\{(\w+)(?::?-((?:[^{}]|\$\{[^{}]*\})*))?\}|\$(\w+)")
OH_MY_ZSH = re.compile(r"^\s*(?:source|\.)\s+\S*oh-my-zsh\.sh\b")
MANJARO = re.compile(r"^\s*(?:source|\.)\s+\S*/manjaro-zsh-config\b")


def text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def _first_word(value):
    try:
        words = shlex.split(value, comments=True)
    except ValueError:
        return ""
    return words[0] if words else ""


# ---- Orte --------------------------------------------------------------------

def own_env(home):
    """Die Umgebung gilt nur für das eigene Home."""
    return os.environ if os.path.realpath(home) == os.path.realpath(os.path.expanduser("~")) else {}


def _expand(value, known):
    """~ und Variablen auflösen; None, wenn eine unbekannt ist."""
    missing = []

    def replace(m):
        found = known.get(m[1] or m[3])
        if found:
            return found
        if m[2] is not None:
            inner = _expand(m[2], known)
            if inner is not None:
                return inner
        missing.append(m[0])
        return ""

    out = VARIABLE.sub(replace, value)
    if missing or "$" in out or "`" in out:
        return None
    return known["HOME"] + out[1:] if out == "~" or out.startswith("~/") else out


def _places(content, known):
    """Pfad-Zuweisungen einer rc-Datei der Reihe nach in known eintragen."""
    for line in content.splitlines():
        m = PLACE.match(line)
        value = _expand(_first_word(m[2]), known) if m else None
        if value:
            known[m[1]] = value


def zdotdir(home, env=None):
    """Ordner der zsh-Dateien: $ZDOTDIR, sonst aus ~/.zshenv, sonst das Home."""
    env = own_env(home) if env is None else env
    known = {**env, "HOME": home}
    if not known.get("ZDOTDIR"):
        _places(text(os.path.join(home, ".zshenv")), known)
    return known.get("ZDOTDIR") or home


def rc_path(home, shell, env=None):
    return os.path.join(zdotdir(home, env) if shell == "zsh" else home, RC[shell])


def histfiles(home, env=None):
    """[(Shell, Pfad)] der History-Dateien, die $HISTFILE oder die rc-Dateien nennen."""
    env = own_env(home) if env is None else env
    found = []
    chosen = env.get("HISTFILE")
    if chosen:      # die Variable sagt nicht, welcher Shell sie gehört
        name = next((s for s in RC if s in chosen), os.path.basename(env.get("SHELL", "")))
        if name in RC:
            found.append((name, chosen))
    for shell in RC:
        known = {**env, "HOME": home}
        known.pop("HISTFILE", None)
        if shell == "zsh":
            _places(text(os.path.join(home, ".zshenv")), known)
            known["ZDOTDIR"] = zdotdir(home, env)
        _places(text(rc_path(home, shell, env)), known)
        if known.get("HISTFILE"):
            found.append((shell, os.path.join(home, known["HISTFILE"])))
    return found


# ---- Werte und Optionen --------------------------------------------------------

def _raise(values, key, least):
    value = values.get(key, "")
    if not re.fullmatch(r"-?\d+", value) or 0 <= int(value) < least:
        values[key] = str(least)


def read(content):
    """(Werte, Zeilennummern, Optionen); die letzte Zuweisung gilt."""
    values, where, options = {}, {}, {}
    carried = ""
    for i, line in enumerate(content.splitlines()):
        m = None if carried else ASSIGN.match(line)
        if m:
            values[m[3]] = REFERENCE.sub(lambda r: values.get(r[1], ""), _first_word(m[4]))
            where[m[3]] = i
            continue
        if OH_MY_ZSH.match(line):       # lib/history.zsh
            options.update(extendedhistory=True, sharehistory=True, histignorespace=True)
            _raise(values, "HISTSIZE", 50000)
            _raise(values, "SAVEHIST", 10000)
            continue
        if MANJARO.match(line):         # /usr/share/zsh/manjaro-zsh-config
            options.update(incappendhistory=True, histignorespace=True, histignorealldups=True)
            values.update(HISTSIZE="10000", SAVEHIST="10000")
            continue
        line = carried + line.split("#")[0]
        if line.rstrip().endswith("\\"):        # der Befehl geht in der nächsten Zeile weiter
            carried = line.rstrip()[:-1] + " "
            continue
        carried = ""
        for part in re.split(r"[;&]+", line):
            words = part.split()
            if words[:1] == ["shopt"] and "histappend" in words:
                options["histappend"] = "-u" not in words
            if words[:1] in (["setopt"], ["unsetopt"]):
                names, on = words[1:], words[0] == "setopt"
            elif words[:1] == ["set"] and words[1:2] in (["-o"], ["+o"]):
                names, on = [w for w in words[2:] if w not in ("-o", "+o")], words[1] == "-o"
            else:
                continue
            for word in names:
                name = word.lower().replace("_", "")
                options[name] = on
                if name.startswith("no"):       # NO_SHARE_HISTORY schaltet SHARE_HISTORY aus
                    options[name[2:]] = not on
    return values, where, options
