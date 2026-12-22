"""Aus einer Befehlszeile werden Programmnamen - ohne Argumente und Pfade."""
import re

# Vorsätze und ihre Optionen, die selbst einen Wert haben
PREFIXES = {
    "sudo": {"-u", "-g", "-h", "-p", "-C", "-D", "-r", "-t", "-U"},
    "doas": {"-u", "-C", "-a"},
    "env": {"-u", "-C"},
    "nice": {"-n"},
    "time": set(),
    "nohup": set(),
    "command": set(),
    "exec": set(),
    "then": set(),
    "do": set(),
    "else": set(),
    "!": set(),
}
NOISE = {"for", "if", "elif", "while", "until", "case", "esac", "done", "fi", "in", "function"}
ALIASES = {"ll": "ls", "la": "ls"}
NAME = re.compile(r"[A-Za-z][\w.+-]{0,40}")


def _segments(line):
    """Zerlegt an | ; & und Zeilenenden, aber nicht innerhalb von Anführungen."""
    line = line.split("<<")[0]                          # Heredoc-Inhalt ist kein Befehl
    line = line.replace("\\\n", " ")
    line = re.sub(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", "_", line)
    line = re.sub(r"(?m)(^|\s)#.*$", "", line)          # Kommentare
    line = re.sub(r"\d*>&\d*|&>", " ", line)            # 2>&1 trennt nicht
    return re.split(r"\|\|?|&&?|;|\n", line)


def programs(line):
    out = []
    for segment in _segments(line.lstrip(":; ")):
        takes_value, skip = set(), False
        for word in segment.split():
            if skip:
                skip = False
            elif word in PREFIXES:
                takes_value = PREFIXES[word]
            elif word.startswith("-"):
                skip = word in takes_value
            elif "=" in word:
                continue
            else:
                name = word.rsplit("/", 1)[-1]
                if name not in NOISE and NAME.fullmatch(name):
                    out.append(ALIASES.get(name, name))
                break
    return out
