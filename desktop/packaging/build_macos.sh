#!/bin/bash
# Build MacroDeck.app for macOS.
#
#   ./packaging/build_macos.sh
#
# Signing is optional. Without MACRODECK_SIGN_IDENTITY the app is built unsigned
# and the virtual gamepad will report the missing entitlement, which is expected.
#
#   MACRODECK_SIGN_IDENTITY="Developer ID Application: Name (TEAMID)" \
#       ./packaging/build_macos.sh

set -euo pipefail

cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-../.venv/bin/python}"

echo "==> icon"
"$PYTHON" tools/make_icon.py

echo "==> pyinstaller"
"$PYTHON" -m PyInstaller --noconfirm --clean packaging/MacroDeck.spec

APP="dist/MacroDeck.app"
if [ ! -d "$APP" ]; then
    echo "build failed: $APP not produced" >&2
    exit 1
fi

if [ -n "${MACRODECK_SIGN_IDENTITY:-}" ]; then
    echo "==> signing with $MACRODECK_SIGN_IDENTITY"
    codesign --force --deep --options runtime --timestamp \
        --entitlements packaging/entitlements.plist \
        --sign "$MACRODECK_SIGN_IDENTITY" "$APP"
    codesign --verify --deep --strict --verbose=2 "$APP"
else
    echo "==> unsigned build (virtual gamepad will report the missing entitlement)"
fi

echo "==> done: $APP"
