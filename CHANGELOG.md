# Changelog

## [Unreleased]

## [0.5.2] - 2026-12-29

### Added
- Release files on GitHub: `histreel.pyz` (one file with Textual, runs with `python3`) and the Debian package, built by a workflow (`build-aux/build-pyz.sh`).
- zsh: the history is found through `HISTFILE` in `~/.zshrc` (also in `~/.bashrc` for bash) and `ZDOTDIR` in `~/.zshenv`, not only at the default paths.
- History check for zsh: `HIST_IGNORE_SPACE`, `INC_APPEND_HISTORY_TIME`, `set -o`, `NO_` options, `setopt` over several lines and the defaults of Oh My Zsh and Manjaro. It warns about `HIST_IGNORE_ALL_DUPS`, which keeps every command only once.
- More secrets: `MYSQL_PWD`, `*_PAT`, `*PRIVATE_KEY`, `*PASSPHRASE`, names with digits or in lower case, `docker run -eNAME=…` and `--env=NAME=…`, subshells, `set -x NAME …` in fish and `$env.NAME = …` in nushell.

### Fixed
- Without timestamps (the zsh default) Histreel only said that there are no dated commands. It now names the missing setting, `histreel check` proposes it, and the password findings appear anyway, values masked.
- `histreel check` no longer reports missing timestamps if the latest history entry has one.
- A line with several secrets showed all but the first in clear text; a quoted value with spaces was masked only up to the first space.
- Clean up reads umlauts in zsh history correctly.

## [0.5.1] - 2026-12-22

### Changed
- Public release on GitHub: GPL-3.0-or-later, English documentation.

## [0.5.0] - 2026-12-21

### Added
- Clean up (`b` in Tips): remove lines with passwords and tokens from bash, zsh, fish and nushell history, delete old copies. With confirmation, no backup, atomic, mode 0600.
- Write (`s` in Sources): write the history-check proposal to `~/.bashrc` and `~/.zshrc`; the old file stays as `.histreel-bak`.
- The history check looks for `HISTCONTROL=ignoreboth` in bash (a leading space keeps a command out of the history).

## [0.4.0] - 2026-12-20

### Added
- Ten new tip rules. Caution: `sudo vim` instead of `sudoedit`, `rm -rf` with a variable or star, `docker run --privileged`, `curl -k`, `StrictHostKeyChecking=no`, `sudo pip install`. Comfort: `cat file | grep`, `kill -9`, `cat file` with `bat` installed, `ls -l` with `eza` installed.
- `histreel muster`: prints only anonymous counts per rule, for voluntary sharing.

## [0.3.1] - 2026-12-20

### Changed
- `Tab` and `Shift+Tab` switch the view.
- Tip "Passwords are in your history": every finding with file, date and the whole command, the value masked. `w` reveals the values (terminal only, never in exports).
- In a small window the tip list scrolls too, the selection stays visible, and both boxes work with the mouse. Tips and tabs are clickable.

## [0.3.0] - 2026-12-20

### Added
- Terminal tips: new TUI view "4 Tips" with habits and security findings
  (passwords in commands, old history copies; on screen only, values masked),
  plus a "Tips" page with up to three habits in story and export.
- Remix: `r` in the story swaps the captions of the page (three variants,
  numbers stay); the export from the TUI keeps the choice.
- Optional: gitleaks for more secrets, tealdeer for examples of frequent commands
  (TUI only).
- Tips for apt/dpkg, dnf, zypper, rpm, AUR helpers and pip.
- "Commits" and "Machine" pages (reboots, Flatpak) in story and export.

## [0.2.0] - 2026-12-20

### Added
- nushell as a source: `history.sqlite3` with timestamps, `history.txt` without
  (counts for the archive only).
- Commands Claude Code typed into the terminal are recognized and no longer
  counted; "Sources" shows their number in a column of its own.

## [0.1.1] - 2026-12-20

### Changed
- The TUI story is redesigned: every page is a sheet of continuous paper in its
  own color, fills the window, with big block letters and a dense version for
  80×24. The old framed card is gone.

### Fixed
- Memory gap: the calendar is a full rectangle, the first week no longer looks shifted.
- Check marks no longer stick to the text (`✓` instead of `✔`, also in `histreel check`).

## [0.1.0] - 2026-12-20

First version as a package (Arch and Debian).

### Added
- Previous-year page (from 20 days of history per year) and fleet page for several machines:
  `histreel merge` and `export --facts`. The facts file has schema 2 now.
- English (`--lang`, otherwise from `LANG`) in pages, HTML story, TUI and command line.
- Package counts from `dpkg.log` (Debian, Ubuntu) and the dnf5 database (Fedora).
- Extra sources git and journal (boots, Flatpak): lines on the receipt and on the desk.
- `histreel check` and in the TUI: review history settings, change as a diff.
- Alias suggestions on the desk.
- TUI (`histreel`): story with quiz, desk and sources, from 80×24; change year, hide names, export as SVG, PNG and HTML.
- Export (`histreel export`): ten pages as SVG, share card, HTML story with print view, PNG; own program names are replaced.
- Numbers from the pacman log.
- Core: reads bash, zsh, fish and atuin; sorts out imports, copies and machine lines; facts as JSON (`histreel facts`), source overview (`histreel sources`).
