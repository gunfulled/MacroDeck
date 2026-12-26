#!/bin/bash
# Program the Uno R3 ATmega16U2 over ISP, using the 328P running ArduinoISP.
#
#   ./program_16u2.sh backup    # read the current 16U2 flash to a file
#   ./program_16u2.sh write     # write usb_bridge.hex to the 16U2
#
# Wiring, 328P pins to the 16U2 ICSP header:
#   D13 -> pin 3 SCK
#   D12 -> pin 1 MISO
#   D11 -> pin 4 MOSI
#   D10 -> pin 5 RESET
#   5V  -> pin 2 VCC
#   GND -> pin 6 GND

set -euo pipefail

PORT="${PORT:-/dev/cu.usbmodem101}"
BAUD="${BAUD:-19200}"
PART="atmega16u2"
HERE="$(cd "$(dirname "$0")" && pwd)"
BACKUP="$HERE/atmega16u2_original.hex"

action="${1:-}"

case "$action" in
    backup)
        echo "==> reading $PART flash to $BACKUP"
        avrdude -c arduino_as_isp -P "$PORT" -b "$BAUD" -p "$PART" \
            -U "flash:r:$BACKUP:i"
        echo "==> backup written: $BACKUP"
        ;;
    write)
        if [ ! -f "$BACKUP" ]; then
            echo "refusing to write: no backup at $BACKUP" >&2
            echo "run '$0 backup' first" >&2
            exit 1
        fi
        if [ ! -f "$HERE/../usb_bridge/usb_bridge.hex" ]; then
            echo "refusing to write: usb_bridge.hex not built" >&2
            exit 1
        fi
        echo "==> writing usb_bridge.hex to $PART"
        avrdude -c arduino_as_isp -P "$PORT" -b "$BAUD" -p "$PART" \
            -U "flash:w:$HERE/../usb_bridge/usb_bridge.hex:i"
        echo "==> verify"
        avrdude -c arduino_as_isp -P "$PORT" -b "$BAUD" -p "$PART" \
            -U "flash:v:$HERE/../usb_bridge/usb_bridge.hex:i"
        ;;
    *)
        echo "usage: $0 backup|write" >&2
        exit 2
        ;;
esac
