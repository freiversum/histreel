"""Vor dem Teilen: eigene Programmnamen durch Platzhalter ersetzen."""
import os
import shutil

from .facts import BUILTINS, CLASSIC, GROUPS, MODERN
from .i18n import tr

COMMON = set("""awk sed head tail sort uniq wc cut tr xargs tee less more man which file stat touch ping ip ss dig
curl wget git systemctl journalctl pacman yay sudo su dmesg lsblk mount umount fdisk dd htop top kill killall pkill
free df du lsof nmcli reboot shutdown poweroff date cal clear history exit echo cat grep find locate chmod chown
tar zip unzip gzip xz zstd ssh-add gpg openssl ffmpeg ffprobe convert magick pandoc yt-dlp mediainfo exiftool
apt apt-get dpkg dnf yum rpm zypper flatpak btop tmux screen zsh bash fish nu python python3 pip pipx uv node npm code claude gedit joe nano vim""".split())
PUBLIC = BUILTINS | COMMON | CLASSIC | MODERN | {n for names in GROUPS.values() for n in names.split()}
SYSTEM_DIRS = ("/usr/bin/", "/usr/sbin/", "/bin/", "/sbin/", "/opt/", "/snap/", "/var/lib/flatpak/")


def is_public(name, which=shutil.which):
    """Allgemein bekanntes Programm? Im Zweifel nein."""
    if name in PUBLIC:
        return True
    if os.path.splitext(name)[1] in (".sh", ".py", ".pl", ".rb"):
        return False
    path = which(name)
    return isinstance(path, str) and path.startswith(SYSTEM_DIRS)


def anonymize(facts, which=None):
    """Kopie der Fakten mit „eigenes Werkzeug N“ statt eigener Namen.

    Welche Namen eigen sind, hat der Rechner entschieden, auf dem sie vorkamen
    (facts["own"]). Rechnernamen entfallen.
    """
    own = facts.get("own") if which is None else None
    alias = {}

    def name(n):
        public = n not in own if own is not None else is_public(n, which or shutil.which)
        if public:
            return n
        return alias.setdefault(n, tr("eigenes Werkzeug {n}", n=len(alias) + 1))

    def pairs(rows):
        return [[name(n), k] for n, k in rows]

    out = {
        **facts,
        "top": pairs(facts["top"]),
        "archive": {**facts["archive"], "top": pairs(facts["archive"]["top"])},
        "follows": [[" → ".join(name(x) for x in pair.split(" → ")), k] for pair, k in facts["follows"]],
    }
    if facts.get("previous"):
        out["previous"] = {**facts["previous"], "rows": [[name(n), a, b] for n, a, b in facts["previous"]["rows"]]}
    if facts.get("machines"):
        out["machines"] = [{**m, "host": None} for m in facts["machines"]]
    out.pop("own", None)
    return out
