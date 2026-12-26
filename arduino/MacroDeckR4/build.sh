#!/bin/bash
# Build MacroDeckR4 for the Arduino UNO R4 WiFi or Minima.
#
#   ./build.sh              # compile for unor4wifi
#   ./build.sh minima       # compile for minima
#   ./build.sh both         # compile for both boards, each into its own dir
#   ./build.sh check        # alias for both, for CI
#   ./build.sh upload       # compile and upload to unor4wifi
#
# The slviajero MCUFRIEND_kbv fork is fetched into .libraries/ because the
# stock library has no RA4M1 support and fails with "#error MCU unsupported".

set -euo pipefail

cd "$(dirname "$0")"

CLI="${CLI:-}"
if [ -z "$CLI" ]; then
    for candidate in \
        "/Applications/Arduino IDE.app/Contents/Resources/app/lib/backend/resources/arduino-cli" \
        "/c/arduino-cli/arduino-cli.exe" \
        "C:/arduino-cli/arduino-cli.exe" \
        "C:/c/arduino-cli/arduino-cli.exe" \
        "$(command -v arduino-cli 2>/dev/null || true)"
    do
        if [ -n "$candidate" ] && [ -x "$candidate" ]; then
            CLI="$candidate"
            break
        fi
    done
fi
if [ -z "$CLI" ]; then
    echo "arduino-cli not found; set CLI=/path/to/arduino-cli" >&2
    exit 1
fi
FORK_URL="https://github.com/slviajero/MCUFRIEND_kbv/archive/refs/heads/master.zip"
LIBDIR="$PWD/.libraries"
FORK="$LIBDIR/MCUFRIEND_kbv"

target="${1:-wifi}"

if [ ! -d "$FORK" ]; then
    echo "==> fetching MCUFRIEND_kbv fork"
    mkdir -p "$LIBDIR"
    tmp="$(mktemp -d)"
    curl -sL --max-time 180 "$FORK_URL" -o "$tmp/fork.zip"
    unzip -q "$tmp/fork.zip" -d "$tmp"
    mv "$tmp/MCUFRIEND_kbv-master" "$FORK"
    rm -rf "$tmp"
fi

# Compile one board into its own output directory, so building both never
# overwrites the other's artifacts.
compile_board() {
    local fqbn="$1" outdir="$2"

    echo "==> compiling for $fqbn"
    # usb_name.h is force-included so the core's guarded USB_NAME becomes
    # "MacroDeck R4" instead of "UNO R4 WiFi". The path is relative because an
    # absolute one breaks when the checkout path contains a space.
    "$CLI" compile --fqbn "$fqbn" --libraries "$LIBDIR" \
        --build-property "compiler.cpp.extra_flags=-include usb_name.h" \
        --output-dir "$outdir" \
        "$PWD"

    local bin="$outdir/MacroDeckR4.ino.bin"
    if [ ! -f "$bin" ]; then
        echo "build failed: $bin not produced" >&2
        return 1
    fi
    echo "==> $fqbn: $(wc -c < "$bin" | tr -d ' ') bytes"
}

case "$target" in
    wifi)
        compile_board arduino:renesas_uno:unor4wifi "$PWD/build"
        ;;
    minima)
        compile_board arduino:renesas_uno:minima "$PWD/build-minima"
        ;;
    both|check)
        # Both boards must build, so a change that breaks one is caught here.
        compile_board arduino:renesas_uno:unor4wifi "$PWD/build"
        compile_board arduino:renesas_uno:minima "$PWD/build-minima"
        echo "==> both boards compiled"
        ;;
    upload)
        compile_board arduino:renesas_uno:unor4wifi "$PWD/build"

        # The 1200-bps touch reset makes the board re-enumerate on a different
        # port, so a port captured before the upload can be gone by the time the
        # write starts. Retry once on the freshly detected port.
        detect_port() {
            "$CLI" board list 2>/dev/null | awk '/renesas_uno|unor4/ {print $1; exit}'
        }

        # The board disappears for a few seconds while it re-enumerates after the
        # 1200-bps touch, so poll instead of checking once.
        wait_for_port() {
            local i=0
            while [ "$i" -lt 20 ]; do
                local found
                found="$(detect_port)"
                if [ -n "$found" ]; then
                    echo "$found"
                    return 0
                fi
                i=$((i + 1))
                sleep 1
            done
            return 1
        }

        PORT="${PORT:-$(detect_port)}"
        if [ -z "$PORT" ]; then
            echo "no R4 port found; set PORT=COM3" >&2
            exit 1
        fi

        echo "==> uploading to $PORT"
        # Each 1200-bps touch reset can move the board to a new port, so retry a
        # few times, re-detecting the port before every attempt.
        attempt=1
        while :; do
            if "$CLI" upload -p "$PORT" --fqbn arduino:renesas_uno:unor4wifi \
                    --input-dir "$PWD/build" "$PWD"; then
                break
            fi
            if [ "$attempt" -ge 3 ]; then
                echo "upload failed after $attempt attempts" >&2
                exit 1
            fi
            attempt=$((attempt + 1))
            NEXT="$(wait_for_port || true)"
            if [ -z "$NEXT" ]; then
                echo "no R4 port found after failed upload; set PORT=COM3" >&2
                exit 1
            fi
            echo "==> retry $attempt on $NEXT"
            PORT="$NEXT"
        done
        ;;
    *)
        echo "usage: $0 [wifi|minima|both|check|upload]" >&2
        exit 2
        ;;
esac
