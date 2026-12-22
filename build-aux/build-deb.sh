#!/bin/sh
# Baut dist/histreel_<Version>_all.deb (braucht dpkg-deb, also im Debian-Container).
set -eu
cd "$(dirname "$0")/.."
version=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' histreel/__init__.py)
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
chmod 755 "$root"
lib=$root/usr/lib/python3/dist-packages/histreel
install -d "$lib/data" "$root/usr/bin" "$root/usr/share/doc/histreel" "$root/DEBIAN" dist
install -m644 histreel/*.py "$lib/"
install -m644 histreel/data/glyphs.json "$lib/data/"
install -m644 README.md CHANGELOG.md LICENSE histreel/data/LICENSE-*.txt "$root/usr/share/doc/histreel/"
cat > "$root/usr/bin/histreel" <<'P'
#!/usr/bin/python3
import sys

from histreel.__main__ import main

sys.exit(main())
P
chmod 755 "$root/usr/bin/histreel"
cat > "$root/DEBIAN/control" <<P
Package: histreel
Version: $version
Architecture: all
Maintainer: Christoph Langner <mail@christoph-langner.de>
Depends: python3 (>= 3.10), python3-textual
Recommends: git, librsvg2-bin
Suggests: gitleaks, tealdeer
Section: utils
Priority: optional
Description: Histreel, dein Terminaljahr als History Wrapped
 Wertet die Shell-History lokal aus: Oberfläche im Terminal und Export als
 SVG, PNG und HTML.
P
# Python-Bytecode beim Entfernen mit wegräumen
printf '#!/bin/sh\nfind /usr/lib/python3/dist-packages/histreel -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true\n' > "$root/DEBIAN/prerm"
chmod 755 "$root/DEBIAN/prerm"
dpkg-deb --root-owner-group --build "$root" "dist/histreel_${version}_all.deb"
