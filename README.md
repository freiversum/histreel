# Histreel

Your Linux terminal year, rewound: a TUI to browse your shell history "wrapped"
style, plus designed exports as SVG, PNG and HTML. Everything runs locally.

Reads bash, zsh, fish, nushell and atuin. Needs Python 3.10 or newer; the TUI
needs [Textual](https://textual.textualize.io/).

## Usage

```bash
histreel                      # the TUI (python3 -m histreel from a checkout)
histreel sources              # which file contributes what?
histreel facts --year 2026    # facts as JSON, -o FILE (mode 600)
histreel export               # pages, share card and story.html into histreel-2026/
histreel check                # review your history settings, shows a diff
histreel muster               # how often each tip rule matched (counts only)
```

The facts hold numbers, program names (own scripts too) and a few well-known
subcommands such as `pacman -S`, but no arguments, paths or hosts. Unknown names
only appear from three calls on, so a mistyped password never lands in a list.

Tests: `python3 -m pytest`.

## Counting rules

- With a timestamp an entry counts for its year, without one only for the archive.
- bash and zsh store no timestamps by default. Add `setopt EXTENDED_HISTORY` to
  `~/.zshrc` or `HISTTIMEFORMAT="%F %T "` to `~/.bashrc`; counting starts from
  then on, older commands get no date. `histreel check` shows what is missing.
- Besides the default paths, `HISTFILE` and `ZDOTDIR` from the environment,
  `~/.zshenv`, `~/.zshrc` and `~/.bashrc` are followed.
- More than 40 entries of one file in the same minute count as an import.
- atuin entries with `exit = -1` have no reliable time.
- nushell: `history.sqlite3` has timestamps, the text file `history.txt` (the
  default) does not; its commands only count for the archive.
- Copies of the same file count once; so does the same event from two shells
  (up to 2 seconds apart).
- Lines starting with `:; ` or containing `/tmp/claude-` are machine-made.
- Commands Claude Code typed into the terminal do not count: same text as a call
  in the transcripts under `~/.claude/projects`, up to 120 seconds later, each
  call once. Lines without a timestamp stay. Matches are cached in
  `~/.cache/histreel/claude.json`; the first run can take a few seconds with
  many transcripts.

## Previous year and several machines

The previous-year page appears on its own when both years have at least 20 days
of history. For several machines:

```bash
histreel facts -o laptop.json            # on every machine
histreel merge laptop.json server.json -o combined.json
histreel export --facts combined.json    # --names shows machine and own names
```

**Facts files are private** (mode 600): they contain the host name and all
detected program names, your own too. Only the exports are meant for sharing.
The TUI always shows just the local machine.

## Language

German if `LC_ALL`, `LC_MESSAGES` or `LANG` starts with `de`, English otherwise.
Force it with `histreel --lang en export`. The English texts live in
`histreel/i18n_en.py`; a missing translation fails a test.

## Install

Arch Linux, from the AUR:

```bash
yay -S histreel
```

Other distributions, one file with Textual included (Python 3.10 or newer):

```bash
curl -LO https://github.com/freiversum/histreel/releases/latest/download/histreel.pyz
python3 histreel.pyz
```

Debian 13 and newer can use the `.deb` from the
[latest release](https://github.com/freiversum/histreel/releases/latest) instead.

From a checkout: `pipx install '.[tui]'`. PNG export needs `resvg` or `rsvg-convert`.

## Export

- up to 15 pages as SVG (1080×1920), a share card (1200×630), `story.html`
- PNG is written too when `resvg` or `rsvg-convert` is installed; `--no-png` skips it
- pages without findings are left out
- your own programs are called "own tool N" and the host name is missing. With
  `--names` both appear. Known is what is on a fixed list or lives in `/usr/bin`,
  `/opt`, Snap or Flatpak, so your own package in `/usr/bin` keeps its name.
- from `pacman.log` only numbers come, no package names.

The font is embedded as paths in `histreel/data/glyphs.json` (Inter/Adwaita Sans
and IBM Plex Mono, SIL OFL 1.1, licenses next to it). Regenerate with
`python3 tools/build_glyphs.py` (needs fontTools).

## TUI

Needs Textual (`python-textual`, or `pip install textual`). From 80×24.

| Key | Effect |
|---|---|
| `1` `2` `3` `4` | Story, Desk, Sources, Tips |
| `Tab`, `Shift+Tab` | next and previous view |
| `r` | in the story: remix, other captions for this page |
| `↑` `↓` | in Tips: choose a tip |
| PgUp PgDn | in Tips: scroll the box |
| `←` `→`, Space | page through the story |
| `a` to `d` | answer the quiz |
| `d` | in Sources: diff for the history check |
| `s` | in Sources: write the proposal to `~/.bashrc` and `~/.zshrc`, the old file stays as `.histreel-bak` |
| `b` | in Tips, for passwords and old copies: clean up |
| `j` | change year |
| `n` | hide own program names |
| `w` | in Tips: reveal the values of found passwords (terminal only) |
| `e` | export to `histreel-YEAR/`, always with replaced names |
| `q` | quit |

The TUI shows real names since it stays on your screen. Press `n` before taking
a screenshot. `e` writes SVG, HTML and, with `resvg` or `rsvg-convert`, PNG.

## Tips

A tip only appears when your history gives a reason. The thresholds are in
`histreel/tips.py`.

- **Habits** (also as a story and export page, at most three, numbers only):
  - Arch: `pacman -Sy package`, `-Rdd` and `--overwrite '*'`, `sudo yay`/`paru`
  - Debian, Ubuntu: `apt-key add`, `--allow-unauthenticated`, `dpkg -i`
  - Fedora, openSUSE: `--nogpgcheck`, `rpm -i`, `zypper up` on Tumbleweed
  - everywhere: `pip --break-system-packages`, `curl … | sh`, `chmod 777`,
    `git push --force`, `cd` despite zoxide, repeated `ssh user@host`,
    `ps | grep`, `clear`, `exit`
  - everywhere, caution: `sudo vim` instead of `sudoedit`, `rm -rf` with a
    variable or star, `docker run --privileged`, `curl -k`,
    `StrictHostKeyChecking=no`, `sudo pip install`
  - everywhere, comfort: `cat file | grep`, `kill -9`, `cat file` (only with
    `bat` installed), `ls -l` (only with `eza` installed)
- **Optional:** with `gitleaks` installed the security check also finds tokens
  and API keys by its rules. With `tealdeer` (command `tldr`, run `tldr --update`
  first) a tip shows examples for your most used commands (tldr-pages, CC BY 4.0).
  Both only in the TUI, never in exports.
- The rules read bash, zsh, fish, nushell and atuin alike; the advice on the
  leading space and on deleting depends on the shell.
- **Security** (TUI only, view "4 Tips"): passwords and tokens in commands and
  leftover `.bash_history` copies. Values are hidden by default; findings appear
  in neither exports nor the facts file. Detection is a pattern list and does not
  catch everything.

## Clean up

The tip "Passwords are in your history" offers `b` to remove the findings. This
is the only place where Histreel changes history files, only in your own home and
after a confirmation with a file list (`v` shows the masked lines).

- bash, zsh, fish and nushell (`history.txt`): whole entries with a secret are
  dropped, in bash with their timestamp, in zsh with continuation lines, in fish
  with `when` and `paths`.
- Old copies such as `.bash_history-22798.tmp` are deleted entirely. Only copies
  with a secret are preselected. The file from `$HISTFILE` is never a copy.
- Writing goes through a temporary file with mode 0600 and `os.replace`. There is
  no backup, it would keep the passwords. The file is re-read for this, so lines
  another shell appended meanwhile stay.
- atuin and nushell with `history.sqlite3` are databases and stay untouched.
- Open terminals may write lines from memory back when they exit. The dialog
  shows how many other shells are running and names `history -c; history -r` for
  bash in the starting terminal.
- Changing the passwords themselves is still up to you.

## Sharing patterns

`histreel muster [--year YEAR] [-o FILE]` prints only how often each tip rule
matched in the year (rule name and number, plus version, year and command
count). No commands, program names, paths or host names, and Histreel sends
nothing. If you like, share the numbers so thresholds and new rules can be
checked against real habits.

## Extra sources

All deliver numbers only, no names or texts.

| Source | What | Condition |
|---|---|---|
| Package log (pacman, apt/dpkg, dnf5) | installed, upgraded, removed | own home only |
| Journal | boots, longest uptime, Flatpak apps and runtimes | own home only; reaches as far back as the journal |
| git | own commits, of those with Claude as co-author, repos | repos up to five folders below home |

For git, what `user.email` (global or in the repo) wrote counts, every commit
once. Network drives, links and hidden folders are skipped.

## History check and aliases

```bash
histreel check
```

Reads `~/.bashrc` and `~/.zshrc` (without included files) and shows what is
missing, with a diff. The command writes nothing; in the TUI `s` writes the
proposal. "Enough" means: at the pace of the last 30 days at least two years.

Alias suggestions only appear on the TUI desk. They show whole command lines and
therefore go into neither the facts nor the exports.

## License

GPL-3.0-or-later, see [LICENSE](LICENSE). The embedded fonts are under SIL OFL 1.1
(see `histreel/data/`).
