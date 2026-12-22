"""Tippt Befehle in echte zsh/fish/nushell (über ein PTY) und prüft, was Histreel daraus liest.

Aus dem Projektordner aufrufen, braucht zsh, fish und nushell:  python3 build-aux/shelltest.py
"""
import os
import pty
import select
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.getcwd())
from histreel.sources import load  # noqa: E402

# (getippt, erwartet)
COMMON = [
    ("echo eins", "echo eins"),
    ("echo 'Grüße aus Ravensburg 🚀'", "echo 'Grüße aus Ravensburg 🚀'"),
    ("echo 'ā ă Ą ă Ń Ⴣ'", "echo 'ā ă Ą ă Ń Ⴣ'"),
    ("echo 'a\\nb'", "echo 'a\\nb'"),
    ("echo C:\\\\temp", "echo C:\\\\temp"),
    ("echo 'zeile1\rzeile2'", "echo 'zeile1\nzeile2'"),
    ("echo lang \\\rweiter", "echo lang \\\nweiter"),
    ("echo ende\\\\", "echo ende\\\\"),
    ("echo '- cmd: x'; echo '  when: 1'", "echo '- cmd: x'; echo '  when: 1'"),
]


NU = [(c, c) for c in ("echo eins", "echo 'Grüße 🚀'", "ls /gibtsnicht")]
NU.append(("echo 'zeile1\rzeile2'", "echo 'zeile1\nzeile2'"))


def drive(argv, env, lines):
    pid, fd = pty.fork()
    if pid == 0:
        os.execvpe(argv[0], argv, env)

    def drain(wait=0.4):
        end = time.time() + wait
        while time.time() < end:
            if select.select([fd], [], [], 0.05)[0]:
                try:
                    out = os.read(fd, 65536)
                except OSError:
                    return
                # fish fragt das Terminal ab und wartet auf Antwort
                if b"\x1b[c" in out or b"\x1b[0c" in out:
                    os.write(fd, b"\x1b[?62;22c")
                if b"\x1b[6n" in out:
                    os.write(fd, b"\x1b[1;1R")

    drain(3)
    for line in lines:
        os.write(fd, line.encode() + b"\r")
        drain()
        time.sleep(0.6)
    os.write(fd, b"exit\r")
    drain(2)
    try:
        os.waitpid(pid, os.WNOHANG)
        os.kill(pid, 9)
    except OSError:
        pass


def run(name, shell, rc=None):
    home = tempfile.mkdtemp()
    env = {"HOME": home, "PATH": os.environ["PATH"], "TERM": "xterm-256color",
           "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    if rc is not None:
        with open(os.path.join(home, ".zshrc"), "w") as fh:
            fh.write(rc)
    start = int(time.time())
    drive([shell, "-i"], env, [t for t, _ in COMMON])
    sources = [s for s in load(home, env) if s.family == shell]
    version = subprocess.run([shell, "--version"], capture_output=True, text=True).stdout.strip()
    print(f"== {name} ({version})")
    bad = 0
    if not sources:
        print("  keine History-Datei:", [p for p, _, f in os.walk(home) for p in f])
        return 1
    events = [e for e in sources[0].events if e.cmd != "exit"]
    want = [w for _, w in COMMON]
    for w in want:
        hit = [e for e in events if e.cmd == w]
        if not hit:
            print("  FEHLT", repr(w))
            bad += 1
        elif (rc is None or "extended" in rc) and not (hit[0].ts and hit[0].ts >= start - 1):
            print("  ZEIT", repr(w), hit[0].ts)
            bad += 1
    for e in events:
        if e.cmd not in want:
            print("  ZUVIEL", repr(e.cmd))
    print(f"  {len(events)} Ereignisse, {len(want)} erwartet, {bad} Fehler")
    if bad:
        print("  roh:", open(sources[0].path, "rb").read()[:1500])
    shutil.rmtree(home)
    return bad


def run_nu(fmt, timed):
    home = tempfile.mkdtemp()
    conf = os.path.join(home, ".config", "nushell")
    os.makedirs(conf)
    with open(os.path.join(conf, "config.nu"), "w") as fh:
        fh.write(f'$env.config.history.file_format = "{fmt}"\n$env.config.show_banner = false\n')
    open(os.path.join(conf, "env.nu"), "w").close()
    env = {"HOME": home, "PATH": os.environ["PATH"], "TERM": "xterm-256color", "LANG": "C.UTF-8"}
    start = int(time.time())
    drive(["nu", "-i"], env, [t for t, _ in NU])
    events = [e for s in load(home, env) if s.family == "nu" for e in s.events if e.cmd != "exit"]
    got = [e.cmd for e in events]
    want = [w for _, w in NU]
    print(f"== nushell {fmt}")
    bad = int(got != want) + int(any(bool(e.ts and e.ts >= start - 1) != timed for e in events))
    if bad:
        print("  erwartet", want, "\n  gelesen ", events)
    print(f"  {len(events)} Ereignisse, {len(want)} erwartet, {bad} Fehler")
    shutil.rmtree(home)
    return bad


base = "HISTFILE=$HOME/.zsh_history\nHISTSIZE=1000\nSAVEHIST=1000\n"
total = run("zsh mit Zeitstempeln", "zsh", base + "setopt extended_history\n")
total += run("zsh ohne Zeitstempel", "zsh", base)
total += run("zsh inc_append_history_time", "zsh", base + "setopt extended_history inc_append_history_time\n")
total += run("fish", "fish")
total += run_nu("plaintext", timed=False)
total += run_nu("sqlite", timed=True)
print("Fehler gesamt:", total)
