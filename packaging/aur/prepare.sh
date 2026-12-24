#!/usr/bin/env bash
# Build the same source asset locally and for release, without embedding its checksum.
set -euo pipefail
cd "$(dirname "$0")/../.."
source packaging/aur/PKGBUILD
archive="$pkgname-$pkgver.tar.gz"
export LC_ALL=C
tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner \
    --mode='u=rwX,go=rX' --exclude=__pycache__ --exclude='*.pyc' \
    --transform="s,^,$pkgname-$pkgver/," -cf - \
    pyproject.toml LICENSE README.md docs CONTRIBUTING.md caelestia_rgb config systemd tests |
    gzip -n > "packaging/aur/$archive"
cd packaging/aur
digest=$(sha256sum "$archive")
sed -i "s/^sha256sums=.*/sha256sums=('${digest%% *}')/" PKGBUILD
makepkg --printsrcinfo > .SRCINFO
