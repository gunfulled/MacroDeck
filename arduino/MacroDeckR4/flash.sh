#!/bin/bash
# Flash MacroDeckR4 and verify the board answers afterwards.
#
#   ./flash.sh              # build, upload with retries, verify
#   ./flash.sh --no-build   # upload the existing build/ without recompiling
#   ./flash.sh --build-only # compile and stop
#
# This board's USB link drops during upload, so a single attempt regularly
# fails with "No device found". Each retry re-detects the port, because the
# port name changes across a reset (usbmodem1101 <-> usbmodem34B7DA5FE8FC2).
#
# Exit codes: 0 flashed and verified, 1 upload failed, 2 verify failed.

set -uo pipefail

cd "$(dirname "$0")"

CLI="${CLI:-/Applications/Arduino IDE.app/Contents/Resources/app/lib/backend/resources/arduino-cli}"
FQBN="${FQBN:-arduino:renesas_uno:unor4wifi}"
BUILD="$PWD/build"
ATTEMPTS="${ATTEMPTS:-8}"
PYTHON="${PYTHON:-$PWD/../../.venv/bin/python}"

do_build=1
build_only=0

for arg in "$@"; do
    case "$arg" in
        --no-build)   do_build=0 ;;
        --build-only) build_only=1 ;;
        -h|--help)    sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $arg" >&2; exit 2 ;;
    esac
done

find_port() {
    if [ -n "${PORT:-}" ] && [ -e "$PORT" ]; then
        echo "$PORT"
        return 0
    fi
    "$CLI" board list 2>/dev/null | awk '/renesas_uno|unor4/ {print $1; exit}'
}

if [ "$do_build" = 1 ]; then
    echo "==> compiling for $FQBN"
    if ! ./build.sh wifi >/tmp/macrodeck_build.log 2>&1; then
        echo "build failed; last lines:" >&2
        tail -15 /tmp/macrodeck_build.log >&2
        exit 1
    fi
    grep -E "Sketch uses|Global variables" /tmp/macrodeck_build.log | sed 's/^/    /'
fi

if [ ! -d "$BUILD" ]; then
    echo "no build directory; run without --no-build" >&2
    exit 1
fi

if [ "$build_only" = 1 ]; then
    echo "==> build only, not uploading"
    exit 0
fi

uploaded=0
for i in $(seq 1 "$ATTEMPTS"); do
    port="$(find_port)"
    if [ -z "$port" ]; then
        echo "attempt $i/$ATTEMPTS: no R4 port yet, waiting"
        sleep 4
        continue
    fi

    out="$("$CLI" upload -p "$port" --fqbn "$FQBN" --input-dir "$BUILD" "$PWD" 2>&1)"
    if echo "$out" | grep -q "Done in"; then
        echo "attempt $i/$ATTEMPTS: uploaded to $port"
        uploaded=1
        break
    fi

    reason="$(echo "$out" | grep -iE "error|failed|no device" | head -1)"
    echo "attempt $i/$ATTEMPTS: ${reason:-upload failed}"
    sleep 5
done

if [ "$uploaded" != 1 ]; then
    echo "upload failed after $ATTEMPTS attempts" >&2
    echo "check the cable, then retry; if it keeps failing, replug the board" >&2
    exit 1
fi

echo "==> verifying over serial"
if [ ! -x "$PYTHON" ]; then
    echo "no python at $PYTHON; skipping verify" >&2
    exit 0
fi

"$PYTHON" - "$ATTEMPTS" <<'PY'
import glob, os, sys, time

attempts = int(sys.argv[1])
try:
    import serial
except ImportError:
    print("pyserial missing; skipping verify")
    sys.exit(0)

def read_lines(port, commands, settle=2.5):
    s = serial.Serial(port, 115200, timeout=0.5, dsrdtr=False, rtscts=False)
    try:
        time.sleep(settle)
        s.reset_input_buffer()
        out = []
        for cmd in commands:
            s.write((cmd + "\n").encode())
            time.sleep(0.45)
            end = time.time() + 0.45
            while time.time() < end:
                line = s.readline().decode("ascii", "replace").strip()
                if line:
                    out.append(line)
        return out
    finally:
        s.close()

for attempt in range(attempts):
    for port in sorted(glob.glob("/dev/cu.usbmodem*")):
        try:
            lines = read_lines(port, ["INFO", "ACT?"])
        except Exception:
            continue
        if not any(l.startswith("LCD_ID") for l in lines):
            continue

        fw = next((l.split("|", 1)[1] for l in lines if l.startswith("FW|")), "?")
        cal = next((l for l in lines if l.startswith("CAL|")), None)
        acts = next((l for l in lines if l.startswith("ACTS")), None)
        buttons = len(acts.split("|")) - 1 if acts else 0

        print(f"    port:     {port}")
        print(f"    firmware: {fw}")
        print(f"    buttons:  {buttons}")
        print(f"    cal:      {cal or 'not stored'}")
        ok = buttons > 0 and cal is not None
        print("    verified" if ok else "    answered, but calibration missing")
        sys.exit(0 if ok else 2)

    time.sleep(3)

print("    no response after retries", file=sys.stderr)
sys.exit(2)
PY

status=$?
if [ "$status" = 0 ]; then
    echo "==> done"
else
    echo "==> flashed, but verify failed" >&2
fi
exit "$status"
