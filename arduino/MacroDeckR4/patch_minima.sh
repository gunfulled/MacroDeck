#!/bin/bash
# Add the missing #ifndef guard around USB_NAME in the Minima variant.
#
#   ./patch_minima.sh          # apply if needed
#   ./patch_minima.sh --check  # report only, change nothing
#   ./patch_minima.sh --revert # restore pins_arduino.h.orig
#
# Why this exists: build.sh force-includes usb_name.h to set
# USB_NAME "MacroDeck R4". The WiFi variant guards its own define with
# #ifndef, so the override wins. The Minima variant does not, so it overwrites
# the override and the board enumerates as "UNO R4 Minima".
#
# This edits the Arduino core, not this repository, so an Arduino core update
# wipes it. Re-run this script after updating the renesas_uno package.
#
# Exit codes: 0 patched or already correct, 1 could not patch, 2 not found.

set -uo pipefail

CORE_ROOT="${CORE_ROOT:-$HOME/Library/Arduino15/packages/arduino/hardware/renesas_uno}"

mode="apply"
for arg in "$@"; do
    case "$arg" in
        --check)  mode="check" ;;
        --revert) mode="revert" ;;
        -h|--help) sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $arg" >&2; exit 2 ;;
    esac
done

# Use the newest installed core; several versions can coexist.
target=""
for dir in "$CORE_ROOT"/*/; do
    [ -f "$dir/variants/MINIMA/pins_arduino.h" ] || continue
    target="${dir%/}/variants/MINIMA/pins_arduino.h"
done

if [ -z "$target" ]; then
    echo "no renesas_uno Minima variant found under $CORE_ROOT" >&2
    echo "install the Arduino UNO R4 core, or set CORE_ROOT" >&2
    exit 2
fi

echo "target: $target"
backup="$target.orig"

if [ "$mode" = "revert" ]; then
    if [ ! -f "$backup" ]; then
        echo "no backup at $backup; nothing to revert" >&2
        exit 1
    fi
    cp -p "$backup" "$target"
    echo "reverted from backup"
    exit 0
fi

if grep -q "^#ifndef USB_NAME" "$target"; then
    echo "already guarded; nothing to do"
    exit 0
fi

if [ "$mode" = "check" ]; then
    echo "NOT guarded: USB_NAME will read \"UNO R4 Minima\""
    exit 1
fi

# Keep the pristine copy once, so --revert always has something to restore.
if [ ! -f "$backup" ]; then
    cp -p "$target" "$backup"
    echo "backup: $backup"
fi

python3 - "$target" <<'PY'
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
text = path.read_text()
old = '#define USB_NAME          "UNO R4 Minima"\n'
new = (
    '#ifndef USB_NAME\n'
    '#define USB_NAME          "UNO R4 Minima"\n'
    '#endif\n'
)

if old not in text:
    print("could not find the USB_NAME define; core layout changed", file=sys.stderr)
    sys.exit(1)

path.write_text(text.replace(old, new, 1))
print("patched")
PY

status=$?
if [ "$status" != 0 ]; then
    exit 1
fi

echo "done; rebuild with ./build.sh minima"
