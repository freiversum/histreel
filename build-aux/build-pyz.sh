#!/bin/sh
# Build dist/histreel.pyz: Histreel and Textual in one file, runs with python3 (>= 3.10).
#   build-aux/build-pyz.sh [SOURCE_DIR]    SOURCE_DIR: tree to package (default: this repo)
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
src=$(cd "${1:-$root}" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 -m pip install --quiet --no-compile --target "$work/app" "$src[tui]"
rm -rf "$work/app/bin"
cat > "$work/app/__main__.py" <<'P'
import sys

from histreel.__main__ import main

sys.exit(main())
P
mkdir -p "$root/dist"
python3 -m zipapp "$work/app" -p "/usr/bin/env python3" -c -o "$root/dist/histreel.pyz"
ls -l "$root/dist/histreel.pyz"
