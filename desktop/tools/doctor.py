"""Environment diagnostics. Short output, one line per check."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.communication.protocol import BAUD_RATE
from app.communication.serial_link import list_ports, probe_port
from app.config.model import default_config_path, load_config
from app.controller.manager import create_backend


def _mark(ok: bool | None) -> str:
    if ok is None:
        return "  --"
    return "  ok" if ok else "FAIL"


def main() -> int:
    failures = 0

    print("MacroDeck doctor")
    print(f"python            {sys.version.split()[0]} {_mark(sys.version_info >= (3, 11))}")
    if sys.version_info < (3, 11):
        failures += 1

    try:
        import PySide6

        print(f"PySide6           {PySide6.__version__} {_mark(True)}")
    except ImportError:
        print(f"PySide6           missing {_mark(False)}")
        failures += 1

    try:
        import serial

        print(f"pyserial          {serial.__version__} {_mark(True)}")
    except ImportError:
        print(f"pyserial          missing {_mark(False)}")
        failures += 1

    backend = create_backend()
    print(f"controller        {backend.name} {_mark(backend.available)}")
    print(f"                  {backend.status}")
    if not backend.available:
        failures += 1

    path = default_config_path()
    config, warnings = load_config(path)
    print(f"configuration     {path} {_mark(not warnings)}")
    for warning in warnings:
        print(f"                  {warning}")

    ports = list_ports()
    print(f"serial ports      {len(ports)} found")

    detected = None
    for port in ports:
        ready = probe_port(port.device, timeout=1.5)
        if ready is not None:
            detected = (port, ready)
            print(f"                  {port.device} is a MacroDeck {_mark(True)}")
            break

    if detected is None:
        print(f"                  no MacroDeck answered at {BAUD_RATE} baud {_mark(False)}")
        print("                  run tools/simulator.py to test without hardware")
        failures += 1

    print()
    print("ready" if failures == 0 else f"{failures} check(s) need attention")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
