#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
VERSION=0.16.0
URL="https://codeload.github.com/vernette/warpscout/tar.gz/refs/tags/v$VERSION"
EXPECTED_SHA256=c21c777239856401f6529e4e2503d9f6ebd9071f78988fe86e35aaefc65a1c20
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT HUP INT TERM

curl -fL --retry 3 "$URL" -o "$WORK/warpscout.tar.gz"
printf '%s  %s\n' "$EXPECTED_SHA256" "$WORK/warpscout.tar.gz" | sha256sum -c -
mkdir "$WORK/src"
tar -xzf "$WORK/warpscout.tar.gz" -C "$WORK/src" --strip-components=1

for patch_file in "$ROOT"/warp-warpscout/patches/*.patch; do
    [ -f "$patch_file" ] || continue
    echo "Applying $(basename "$patch_file")"
    if [ "$(basename "$patch_file")" = "160-candidate-metrics.patch" ]; then
        sed -n '95,125p' "$WORK/src/main.go"
    fi
    patch -d "$WORK/src" -p1 --batch --forward --fuzz=0 < "$patch_file"
done

(
    cd "$WORK/src"
    go build -o "$WORK/warp-warpscout" .
)
"$WORK/warp-warpscout" scan --help 2>&1 | grep -q -- '--metrics'

echo "WARPSCOUT patch and build tests passed."
