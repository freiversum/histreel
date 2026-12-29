"""Tipps fürs Terminal, nur aus Anlässen, die in der History stehen.

Zwei Sorten: Gewohnheiten sind reine Zahlen und gehen in die Fakten, also auch
in Export und Zusammenführen. Sicherheitsfunde (Passwörter, alte Kopien) zeigt
nur die TUI; sie landen nie in Fakten, Export oder Dateien.
"""
import datetime as dt
import os
import re
import shutil
from collections import Counter
from dataclasses import dataclass, field

from . import external
from .commands import programs
from .i18n import plural, tr
from .shellrc import rc_path, read

# ---- Gewohnheiten ----------------------------------------------------------

CMD = r"(?:^|[;&|]\s*)(?:(?:sudo|doas)\s+)?"       # Anfang eines Befehls, nicht ein Wort im Text
ARGS = r"\b[^|;&]*?\s"                               # beliebige Argumente davor
HABITS = {
    # Arch
    "sy": r"\b(?:pacman|yay|paru)\s+-Sy\s+(?![-&|;>])\S",
    "pacforce": CMD + r"pacman(?:\s+-R[a-z]*dd|" + ARGS + r"--overwrite[ =]['\"]?\*)",
    "aurroot": r"(?:^|[;&|]\s*)(?:sudo|doas)\s+(?:yay|paru)\b",
    # Debian, Ubuntu
    "aptkey": r"\bapt-key\s+add\b",
    "aptunsafe": CMD + r"apt(?:-get)?" + ARGS + r"(?:--allow-unauthenticated|--force-yes)\b",
    "dpkg": CMD + r"dpkg\s+(?:-i|--install)\s+\S*\.deb\b",
    # Fedora, openSUSE
    "nogpg": CMD + r"(?:dnf5?|yum|zypper)" + ARGS + r"--no-?gpg-?checks?\b",
    "rpm": CMD + r"rpm\s+-[iU][vh]*\s+\S*\.rpm\b",
    "zypperup": CMD + r"zypper(?:\s+-\S+)*\s+(?:up|update)\s*(?:$|[;&|]|-)",
    # überall
    "breaksys": r"\bpip3?\b[^|;&]*--break-system-packages\b",
    "psgrep": r"\bps\b[^|;&]*\|\s*grep\b",
    "clear": r"^clear$",
    "exit": r"^(?:exit|logout)$",
    "chmod": r"\bchmod\s+(?:-\w+\s+)*0?777\b",
    "curlsh": r"\b(?:curl|wget)\b[^|;&]*\|\s*(?:sudo\s+)?(?:ba|z|fi)?sh\b",
    "force": r"\bgit\b[^|;&]*\bpush\b[^|;&]*\s(?:-f|--force)(?=\s|$)",
    "sudoedit": r"^sudo\s+(?:-\S+\s+)*(?:vim?|nvim|nano|emacs|micro|gedit|hx)\s+\S",
    "rmvar": r"\brm\s+-\w*[rR]\w*\s+(?:--\s+)?(?:[^|;&]*\$\{?\w+(?!\w|:\?)|(?:\./|~/|/)?\*(?:\s|$))",
    "privileged": r"\b(?:docker|podman)\b[^|;&]*\s--privileged\b",
    "insecure": r"\bcurl\b[^|;&]*\s(?:-[a-zA-Z]*k[a-zA-Z]*|--insecure)(?=\s|$)|\bwget\b[^|;&]*--no-check-certificate",
    "hostkey": r"StrictHostKeyChecking[= ]+no\b",
    "sudopip": r"^sudo\s+(?:-\S+\s+)*pip3?\s+install\b",
    "uselesscat": r"^cat\s+[^\s|;&<>$-][^\s|;&<>$]*\s*\|\s*(?:grep|head|tail|wc|sort|awk|sed|less|cut|uniq)\b",
    "kill9": r"^(?:sudo\s+)?(?:kill|pkill|killall)\s+(?:-9|-KILL|-s\s*(?:9|KILL))\b",
}
# nur zählen, wenn das bessere Programm installiert ist
BETTER = {
    "bat": ("catbat", r"^cat\s+[^\s|;&<>$-][^|;&<>]*$"),
    "eza": ("lseza", r"^ls\s+-\w*l\w*(?:\s|$)"),
}
# cd, cd -, cd .. und cd ~ ersetzt z nicht, sie zählen deshalb nicht
CD, Z = re.compile(r"^cd\s+(?!(?:-|~|\.\.(?:/\.\.)*/?)\s*$)\S"), re.compile(r"^zi?(?:\s|$)")
SSH = re.compile(r"^ssh\s+(?:\S+@\S+\s*$|-[pi]\s)")
REPEATED = 5        # so oft dieselbe ssh-Zeile: lohnt einen Eintrag


def installed_better():
    """Welche der besseren Programme (bat, eza) auf diesem Rechner stehen."""
    return [tool for tool in BETTER if shutil.which(tool)]


def habits(commands, zoxide=False, tumbleweed=False, tools=()):
    """Zählungen zu den Befehlen eines Jahres. cd und z nur, wo zoxide bereitsteht, cat und ls -l nur mit bat und eza."""
    found = {key: sum(bool(re.search(rx, c)) for c in commands) for key, rx in HABITS.items()}
    for tool, (key, rx) in BETTER.items():
        found[key] = sum(bool(re.search(rx, c)) for c in commands) if tool in tools else 0
    if not tumbleweed:      # auf Leap ist zypper up richtig
        found["zypperup"] = 0
    lines = Counter(c for c in commands if SSH.search(c))
    found["ssh"] = sum(lines.values())
    found["ssh_repeated"] = sum(n >= REPEATED for n in lines.values())
    found["cd"] = sum(bool(CD.search(c)) for c in commands) if zoxide else 0
    found["z"] = sum(bool(Z.search(c)) for c in commands) if zoxide else 0
    return found


def zoxide_ready(home):
    """zoxide in einer rc-Datei eingerichtet, und zwar als eigener Befehl z."""
    nu = os.path.join(".config", "nushell")
    for rc in (".bashrc", rc_path(home, "zsh"), os.path.join(".config", "fish", "config.fish"),
               os.path.join(nu, "config.nu"), os.path.join(nu, "env.nu")):
        for line in _read(home, rc).splitlines():
            code = line.split("#")[0]
            if "zoxide init" in code and not re.search(r"--cmd[ =]cd\b", code):
                return True
    return False


@dataclass
class Tip:
    key: str
    level: str                  # danger, risk, comfort
    title: str
    count: str
    found: list = field(default_factory=list)   # (Ort, Zeile)
    items: list = field(default_factory=list)   # Geheimnisse: (Datei, verdeckt, echt, Anzahl, zuletzt), nur in der TUI
    now: list = field(default_factory=list)
    later: list = field(default_factory=list)
    note: str = ""
    big: str = ""               # Exportseite: Zahl, Stichwort, zwei Zeilen
    head: str = ""
    rows: list = field(default_factory=list)
    sections: list = field(default_factory=list)    # (Überschrift, Zeilen), nur in der TUI


def example_tips(cleaned, year):
    """Ein Tipp mit tldr-Beispielen zu den häufigsten Befehlen, falls tealdeer da ist."""
    now = [cmd for ts, cmd in cleaned.timed if dt.datetime.fromtimestamp(ts).year == year]
    found = external.examples(now, [*(cmd for _, cmd in cleaned.timed), *cleaned.archive])
    if not found:
        return []
    return [Tip("tldr", "comfort", tr("Neues zu deinen häufigsten Befehlen"),
                tr("{n} Befehle", n=len(found)) if len(found) > 1 else tr("1 Befehl"),
                sections=external.example_rows(found), note=tr("Beispiele: tldr-pages, CC BY 4.0"))]


def is_tumbleweed(path="/etc/os-release"):
    return bool(re.search(r"^ID=[\"']?opensuse-(?:tumbleweed|slowroll)", _read("/", path), re.M))


def habit_tips(found):
    """Tipps aus den Zählungen, Riskantes zuerst."""
    h = Counter(found or {})
    out = []

    def add(key, level, title, n, head, rows, later, big=""):
        out.append(Tip(key, level, title, big or f"{n}×", later=later, big=big or f"{n}×", head=head, rows=rows))

    if h["sy"]:
        add("sy", "risk", tr("pacman -Sy paket: halbe Updates"), h["sy"], tr("halbe Updates"),
            [tr("pacman -Sy paket kann Programme"), tr("kaputt machen. Nimm -Syu paket.")],
            [tr("-Sy holt neue Paketlisten, aktualisiert aber den Rest nicht."),
             tr("Besser: sudo pacman -Syu paket")])
    if h["pacforce"]:
        add("pacforce", "risk", tr("pacman mit Gewalt: -Rdd, --overwrite '*'"), h["pacforce"], tr("Prüfung umgangen"),
            [tr("-Rdd und --overwrite '*' schalten"), tr("Schutz ab. Erst die Ursache suchen.")],
            [tr("pacman -Qo datei zeigt, wem eine Datei gehört.")])
    if h["aurroot"]:
        add("aurroot", "risk", tr("AUR-Helfer laufen nie mit sudo"), h["aurroot"], "sudo yay",
            [tr("yay und paru fragen selbst nach"), tr("sudo, sobald sie es brauchen.")], [tr("Besser: yay -S paket")])
    if h["aptkey"]:
        add("aptkey", "risk", tr("apt-key ist abgeschafft"), h["aptkey"], "apt-key add",
            [tr("Schlüssel gehören nach"), tr("/etc/apt/keyrings, mit signed-by.")],
            [tr("In der Quelle: [signed-by=/etc/apt/keyrings/name.gpg]")])
    if h["aptunsafe"]:
        add("aptunsafe", "risk", tr("apt ohne Signaturprüfung"), h["aptunsafe"], tr("ungeprüft"),
            [tr("So installiert apt Pakete, die"), tr("niemand unterschrieben hat.")],
            [tr("Besser den Schlüssel der Quelle einrichten.")])
    if h["nogpg"]:
        add("nogpg", "risk", tr("Pakete ohne GPG-Prüfung"), h["nogpg"], tr("ohne GPG"),
            [tr("So läuft auch ein verändertes"), tr("Paket ohne Warnung durch.")],
            [tr("Besser den Schlüssel der Quelle importieren.")])
    if h["zypperup"]:
        add("zypperup", "risk", tr("Tumbleweed: zypper dup statt up"), h["zypperup"], "zypper up",
            [tr("Tumbleweed ist auf zypper dup"), tr("ausgelegt, up reicht dort nicht.")], [tr("Besser: sudo zypper dup")])
    if h["breaksys"]:
        add("breaksys", "risk", tr("pip an der Paketverwaltung vorbei"), h["breaksys"], tr("pip am System"),
            [tr("Das kann Systemwerkzeuge brechen."), tr("Nimm pipx oder eine venv.")],
            [tr("pipx install name, oder python3 -m venv .venv")])
    if h["dpkg"]:
        add("dpkg", "comfort", tr("dpkg -i: apt löst Abhängigkeiten mit"), h["dpkg"], "dpkg -i",
            [tr("apt install ./paket.deb holt"), tr("fehlende Pakete gleich dazu.")], [tr("Besser: sudo apt install ./paket.deb")])
    if h["rpm"]:
        add("rpm", "comfort", tr("rpm -i: besser über die Paketverwaltung"), h["rpm"], "rpm -i",
            [tr("dnf oder zypper install ./x.rpm"), tr("holen Abhängigkeiten dazu.")],
            [tr("Fedora: sudo dnf install ./paket.rpm"), tr("openSUSE: sudo zypper install ./paket.rpm")])
    if h["curlsh"]:
        add("curlsh", "risk", tr("Skripte direkt aus dem Netz ausgeführt"), h["curlsh"], "curl | sh",
            [tr("Erst laden, lesen, dann ausführen."), tr("Sonst läuft, was gerade kommt.")],
            [tr("curl -o install.sh …, dann less install.sh")])
    if h["chmod"]:
        add("chmod", "risk", tr("chmod 777: alle dürfen alles"), h["chmod"], "chmod 777",
            [tr("Damit darf jeder Benutzer schreiben."), tr("Meist reicht 755 oder 644.")],
            [tr("chmod u+x datei oder chmod 755 ordner")])
    if h["force"]:
        add("force", "risk", tr("git push --force überschreibt Fremdes"), h["force"], "push --force",
            [tr("--force-with-lease bricht ab, wenn"), tr("jemand anderes gepusht hat.")],
            [tr("Besser: git push --force-with-lease")])
    if h["sudoedit"]:
        add("sudoedit", "risk", tr("sudo vim: besser sudoedit"), h["sudoedit"], "sudo vim",
            [tr("sudo vim startet den Editor als root,"), tr("samt Plugins aus deinem Profil.")],
            [tr("Besser: sudoedit /pfad/datei"), tr("Der Editor läuft als du, nur das Speichern als root.")])
    if h["rmvar"]:
        add("rmvar", "risk", tr("rm -rf mit Variable oder Stern"), h["rmvar"], "rm -rf $VAR",
            [tr("Ist die Variable leer, trifft rm -rf"), tr("das falsche Verzeichnis.")],
            [tr("Besser: rm -rf -- \"${DIR:?}\"/cache"), tr("${DIR:?} bricht ab, wenn DIR leer ist."),
             tr("Bei einem Stern vorher mit ls prüfen, was er trifft.")])
    if h["privileged"]:
        add("privileged", "risk", tr("Container mit --privileged"), h["privileged"], "--privileged",
            [tr("Der Container bekommt fast alle"), tr("Rechte des Hosts.")],
            [tr("Besser nur die eine Fähigkeit freigeben:"), tr("docker run --cap-add=NAME …")])
    if h["insecure"]:
        add("insecure", "risk", tr("curl -k: Zertifikat wird nicht geprüft"), h["insecure"], "curl -k",
            [tr("Ohne Prüfung kann jemand dazwischen"), tr("sitzen und mitlesen.")],
            [tr("Besser das passende Zertifikat angeben:"), tr("curl --cacert datei.pem URL")])
    if h["hostkey"]:
        add("hostkey", "risk", tr("SSH ohne Prüfung des Hostschlüssels"), h["hostkey"], "Hostkey: no",
            [tr("Damit merkst du nicht, wenn ein"), tr("fremder Rechner antwortet.")],
            [tr("Besser: -o StrictHostKeyChecking=accept-new"), tr("Das nimmt neue Schlüssel auf und warnt bei geänderten.")])
    if h["sudopip"]:
        add("sudopip", "risk", tr("sudo pip install: pip als root"), h["sudopip"], "sudo pip",
            [tr("pip als root schreibt ins System"), tr("und stört die Paketverwaltung.")],
            [tr("pipx install name, oder python3 -m venv .venv")])
    if h["cd"] >= 20 and not h["z"]:
        add("zoxide", "comfort", tr("zoxide ist da, du tippst cd"), h["cd"], tr("z getippt"),
            [tr("zoxide ist eingerichtet, du hast"), tr("{n}-mal cd genommen. Probier z.", n=h["cd"])],
            [tr("z name springt in den Ordner, den du oft besuchst.")], big="0×")
        out[-1].count = f"{h['cd']} : 0"
    if h["ssh_repeated"]:
        add("ssh", "comfort", tr("SSH-Ziele in ~/.ssh/config legen"), h["ssh"], tr("ssh mit user@host"),
            [tr("Ein Eintrag in ~/.ssh/config,"), tr("dann reicht ssh name.")],
            [tr("Host name / HostName … / User … in ~/.ssh/config")])
    if h["psgrep"] >= 5:
        add("psgrep", "comfort", tr("ps | grep: dafür gibt es pgrep"), h["psgrep"], "ps | grep",
            [tr("pgrep -af name findet Prozesse"), tr("ohne den grep in der Liste.")], [tr("Besser: pgrep -af name")])
    if h["clear"] >= 10:
        add("clear", "comfort", tr("clear geht auch mit Strg+L"), h["clear"], tr("clear getippt"),
            [tr("Strg+L räumt den Schirm auf,"), tr("auch mitten in einer Zeile.")], [tr("Taste: Strg+L")])
    if h["exit"] >= 20:
        add("exit", "comfort", tr("exit geht auch mit Strg+D"), h["exit"], tr("exit getippt"),
            [tr("Strg+D in einer leeren Zeile"), tr("beendet die Shell.")], [tr("Taste: Strg+D")])
    if h["uselesscat"] >= 5:
        add("uselesscat", "comfort", tr("cat datei | grep: grep liest die Datei selbst"), h["uselesscat"], "cat | grep",
            [tr("grep, head, tail und Co. nehmen"), tr("die Datei als Argument.")], [tr("Besser: grep muster datei")])
    if h["kill9"] >= 3:
        add("kill9", "comfort", tr("kill -9: erst kill ohne -9"), h["kill9"], "kill -9",
            [tr("-9 lässt dem Programm keine Zeit"), tr("zum Aufräumen.")], [tr("Erst kill PID, nach ein paar Sekunden kill -9 PID")])
    if h["catbat"] >= 10:
        add("catbat", "comfort", tr("cat datei: bat ist schon da"), h["catbat"], "cat datei",
            [tr("bat zeigt Dateien mit Farbe und"), tr("Zeilennummern, es ist installiert.")], [tr("Besser: bat datei")])
    if h["lseza"] >= 10:
        add("lseza", "comfort", tr("ls -l: eza ist schon da"), h["lseza"], "ls -l",
            [tr("eza zeigt Rechte und Größen"), tr("lesbarer, es ist installiert.")], [tr("Besser: eza -l --git")])
    return out


# ---- Sicherheit (nur TUI) --------------------------------------------------

LITERAL = r"(?![\"']?[$<{`])[\"']?"     # keine Variable, kein Platzhalter
VALUE = r"""(?P<v>(?<=')[^']{3,}|(?<=")[^"]{3,}|[^\s"']\S+[^\s"'])"""      # in Anführungszeichen bis zu deren Ende
# Variablennamen: groß mit dem Wort an beliebiger Stelle, klein nur mit dem Wort am Ende
NAME = (r"((?:[A-Z0-9_]*(?:PASSWORD|PASSWD|PASSWORT|PASSPHRASE|(?<!MAX_)TOKEN(?!IZ)|SECRET|API_?KEY|PRIVATE_KEY)[A-Z0-9_]*"
        r"|[A-Z0-9_]+_(?:PWD|PAT)|(?:[a-z0-9_]*_)?(?:password|passwd|passwort|(?<!max_)token|secret|api_?key)))")
SECRETS = [     # (Muster, Anzeige); Gruppe 1 benennt den Fund, nie den Wert
    (rf"(?:^|\s)(--(?:password|passwd|token|api-?key|secret|client-secret))(?:=|\s+){LITERAL}(?!id=)(?!-){VALUE}", "{0} ••••••"),
    (rf"Authorization:\s*(Bearer|Basic|token)\s+(?=[\w.+/=-]*\d){LITERAL}(?P<v>[\w.+/=-]{{12,}})", "Authorization: {0} ••••••"),
    (rf"\b(sshpass)\s+-p\s*{LITERAL}(?P<v>[^\s\"']+)", "{0} -p ••••••"),
    (rf"\b(mysql|mariadb|mysqldump)\b[^|;&]*\s-p{LITERAL}(?P<v>[^\s\"']+)", "{0} -p••••••"),
    (rf"\b(\w+)://[^/\s:@'\"]+:{LITERAL}(?P<v>[^/\s@'\"]{{3,}})@", "{0}://…:••••••@…"),
    (rf"\bcurl\b[^|;&]*\s(-u|--user)\s+['\"]?[^\s:'\"]+:{LITERAL}(?P<v>[^\s'\"]{{3,}})", "{0} …:••••••"),
    (rf"(?:^|[\s;&|(`\"']|\s-e|--env=|--build-arg=){NAME}={LITERAL}(?![/~]){VALUE}", "{0}=••••••"),
    (rf"\bset\s+(?!-\w*[eq]|--erase|--query)(?:--?[\w-]+\s+)*{NAME}\s+{LITERAL}(?![/~]){VALUE}", "{0} ••••••"),       # fish
    (rf"\$env\.{NAME}\s*=\s*{LITERAL}(?![/~]){VALUE}", "{0} = ••••••"),       # nushell
    (r"(\becho\b)(?P<v>[^|;&]*)\|\s*sudo\s+-S\b", "echo •••••• | sudo -S"),
    (r"\b(ghp_|gho_|github_pat_|glpat-|xoxb-|xoxp-)(?P<v>[\w-]{16,})", "{0}••••••"),
    (r"\b(AKIA)(?P<v>[0-9A-Z]{16})\b", "{0}••••••"),
]
SECRETS = [(re.compile(rx), show) for rx, show in SECRETS]


def mask(cmd, extra=None):
    """cmd mit allen Geheimnissen verdeckt: (verdeckt, echte Werte) oder None.

    extra: weitere Werte, etwa von gitleaks, durch Zeilenumbruch getrennt."""
    found = {}          # Wert -> Stelle
    for rx, _ in SECRETS:
        for m in rx.finditer(cmd):
            if m["v"].strip():
                found.setdefault(m["v"], m.start("v"))
    for value in (extra or "").split("\n"):
        if value and value in cmd:
            found.setdefault(value, cmd.index(value))
    if not found:
        return None
    hidden = cmd
    for value in sorted(found, key=len, reverse=True):      # lange zuerst, ein kurzer kann darin stecken
        hidden = hidden.replace(value, "••••••")
    whole = [v for v in sorted(found, key=found.get) if not any(v != w and v in w for w in found)]
    return hidden, " · ".join(whole)


def secret(cmd):
    """Verdeckte Anzeige des ersten Geheimnisses in cmd, sonst None."""
    for rx, show in SECRETS:
        m = rx.search(cmd)
        if m:
            return show.format(m[1])
    return None


def _read(home, name):
    try:
        with open(os.path.join(home, name), encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def space_advice(home, families):
    """Sätze dazu, ob ein Leerzeichen vor dem Befehl ihn aus der History hält."""
    out = []
    if "bash" in families:
        ok = re.search(r"^[^#\n]*HISTCONTROL=[\"']?[\w:]*ignore(?:space|both)", _read(home, ".bashrc"), re.M)
        out.append(tr("bash: Leerzeichen vor den Befehl, bei dir schon aktiv.") if ok else
                   tr("bash: HISTCONTROL=ignoreboth in ~/.bashrc, dann Leerzeichen davor."))
    if "zsh" in families:
        ok = read(_read(home, rc_path(home, "zsh")))[2].get("histignorespace")
        out.append(tr("zsh: Leerzeichen vor den Befehl, bei dir schon aktiv.") if ok else
                   tr("zsh: setopt HIST_IGNORE_SPACE, dann Leerzeichen davor."))
    if {"fish", "nu"} & set(families):
        out.append(tr("fish und nushell: Leerzeichen davor reicht."))
    return out


ADVICE = {
    "qpdf": "qpdf: --password-file=DATEI statt --password",
    "curl": "curl: -H @DATEI statt Token in der Zeile",
    "sshpass": "SSH-Schlüssel statt sshpass",
    "mysql": "mysql: -p ohne Wert, dann fragt es nach",
    "mariadb": "mysql: -p ohne Wert, dann fragt es nach",
}


LEFTOVER = re.compile(r"\.bash_history-\d+\.tmp")    # bleibt liegen, wenn bash beim Kürzen abbricht
DATABASES = (".db", ".sqlite3")


def delete_advice(paths):
    """Wie man eine Zeile wirklich loswird. history -d allein ändert die Datei nicht."""
    out = []
    if any(not p.endswith(DATABASES) for p in paths):
        out.append(tr("Andere Terminals schließen, Zeile in der Datei löschen."))
        if any("bash" in os.path.basename(p) for p in paths):
            out.append(tr("history -d allein reicht nicht."))
    if any(p.endswith(DATABASES) for p in paths):
        out.append(tr("In atuin/nushell dort löschen, die Datei ist eine Datenbank."))
    return out


def private_tips(sources, home, env=None):
    """Sicherheitsfunde aus allen History-Dateien, auch aus liegengebliebenen Kopien."""
    hits = Counter()        # (Datei, verdeckte Zeile, echte Zeile)
    last = {}
    used, copies, lines, where = set(), [], 0, set()
    env = os.environ if env is None else env
    chosen = os.path.realpath(env["HISTFILE"]) if env.get("HISTFILE") else None
    extra = external.gitleaks([e.cmd for s in sources for e in s.events])
    for src in sources:
        base = os.path.basename(src.path)
        copy = bool(LEFTOVER.fullmatch(base)) and os.path.realpath(src.path) != chosen
        if copy:
            copies.append(base)
            lines += len(src.events)
        for event in src.events:
            hidden = mask(event.cmd, extra.get(event.cmd, (None, None))[1])
            if not hidden:
                continue
            name = next(iter(programs(event.cmd)), "")
            used.add(name)
            where.add(src.path)
            key = (base, *hidden)
            hits[key] += 1
            if event.ts:
                last[key] = max(last.get(key, 0), event.ts)
    out = []
    if hits:
        total = sum(hits.values())
        items = [(base, shown, real, n, last.get((base, shown, real)))
                 for (base, shown, real), n in sorted(hits.items(), key=lambda kv: (-(last.get(kv[0]) or 0), kv[0]))]
        later = space_advice(home, {s.family for s in sources})
        later += list(dict.fromkeys(tr(ADVICE[n]) for n in sorted(used) if n in ADVICE))
        out.append(Tip("geheim", "danger", tr("Passwörter stehen in der History"), plural(total, "Zeile", "Zeilen"), items=items,
                       now=[tr("Passwörter und Tokens ändern, sie gelten als bekannt."), *delete_advice(where)],
                       later=later, note=tr("In der Prozessliste bleibt ein getipptes Passwort trotzdem sichtbar.")))
    if copies:
        bad = sum(n for (base, _, _), n in hits.items() if base in copies)
        out.append(Tip("kopien", "danger" if bad else "risk", tr("Alte History-Kopien liegen herum"),
                       tr("1 Datei") if len(copies) == 1 else tr("{n} Dateien", n=len(copies)),
                       found=[(name, "") for name in copies],
                       now=[tr("{n} Zeilen liegen darin, davon {bad} mit Geheimnis.", n=lines, bad=bad),
                            tr("Ansehen und löschen, in der TUI mit b.")]))
    return out
