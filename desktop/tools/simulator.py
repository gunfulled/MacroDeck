"""A simulated MacroDeck, so the whole stack runs without hardware.

It creates a pseudo-terminal that speaks the same line protocol as the firmware,
which lets the desktop application connect, synchronise configuration and receive
button events exactly as it would from a real Uno.

Command line:
    python tools/simulator.py

It prints the device path to open in the app, then accepts commands on stdin:

    press 3        emit BTN|3|DOWN
    release 3      emit BTN|3|UP
    tap 5          press then release
    page 2         switch page and emit PAGE|2
    state          print the current button table
    quit
"""

from __future__ import annotations

import os
import select
import sys
import threading
import time

try:
    import pty
    import tty
except ImportError:  # Windows has no pty/tty/termios
    pty = None
    tty = None

FIRMWARE = "1.1.0-sim"
BUTTON_COUNT = 24
BUTTONS_PER_PAGE = 6
PAGE_COUNT = 4
MAX_PAGES = 48


class SimulatedDeck:
    """Speaks the MacroDeck protocol over a pty."""

    def __init__(self) -> None:
        if pty is None or tty is None:
            raise RuntimeError("the simulator needs pty, which this platform lacks")
        self.master, self.slave = pty.openpty()
        tty.setraw(self.slave)
        self.path = os.ttyname(self.slave)
        self.received: list[str] = []
        self.page = 1
        self.page_count = PAGE_COUNT
        self.labels = {i: f"Button {i}" for i in range(1, BUTTON_COUNT + 1)}
        self.colours = {i: "#315A86" for i in range(1, BUTTON_COUNT + 1)}
        self._stop = False
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="sim-deck", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        buffer = b""
        while not self._stop:
            try:
                ready, _, _ = select.select([self.master], [], [], 0.05)
            except (OSError, ValueError):
                return
            if not ready:
                continue
            try:
                chunk = os.read(self.master, 512)
            except OSError:
                return
            if not chunk:
                return
            buffer += chunk
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                text = line.decode("ascii", "replace").strip()
                if text:
                    with self._lock:
                        self.received.append(text)
                    self.handle(text)

    def handle(self, line: str) -> None:
        if line == "PING":
            self.emit(f"PONG|{int(time.monotonic() * 1000) % 100000}")
        elif line == "SYNC":
            self.emit(f"READY|{FIRMWARE}|{self.page_count * BUTTONS_PER_PAGE}|{self.page_count}")
        elif line.startswith("PAGES|"):
            count = line.split("|", 1)[1]
            if count.isdigit() and 1 <= int(count) <= MAX_PAGES:
                self.page_count = int(count)
                if self.page > self.page_count:
                    self.page = self.page_count
                self.emit(f"PAGES|{self.page_count}")
            else:
                self.emit("ERR|PAGES|out of range")
        elif line.startswith("PAGE|"):
            page = line.split("|", 1)[1]
            if page.isdigit() and 1 <= int(page) <= self.page_count:
                self.page = int(page)
                self.emit(f"PAGE|{self.page}")
            else:
                self.emit("ERR|PAGE|out of range")
        elif line.startswith("SET|"):
            parts = line.split("|")
            if len(parts) < 4:
                self.emit("ERR|SET|malformed")
                return
            _, raw_id, label, colour = parts[:4]
            if not raw_id.isdigit() or not 1 <= int(raw_id) <= self.page_count * BUTTONS_PER_PAGE:
                self.emit("ERR|SET|id out of range")
                return
            button_id = int(raw_id)
            self.labels[button_id] = label[:12]
            self.colours[button_id] = colour.upper()
            self.emit(f"ACK|SET|{button_id}")
        else:
            self.emit("ERR|CMD|unknown")

    def emit(self, line: str) -> None:
        try:
            os.write(self.master, (line + "\n").encode("ascii"))
        except OSError:
            pass

    def press(self, button_id: int) -> None:
        self.emit(f"BTN|{button_id}|DOWN")

    def release(self, button_id: int) -> None:
        self.emit(f"BTN|{button_id}|UP")

    def tap(self, button_id: int) -> None:
        self.press(button_id)
        self.release(button_id)

    def stop(self) -> None:
        self._stop = True
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        for fd in (self.master, self.slave):
            try:
                os.close(fd)
            except OSError:
                pass


def main() -> int:
    deck = SimulatedDeck()
    deck.start()

    print(f"Simulated MacroDeck on {deck.path}")
    print("Commands: press N | release N | tap N | page N | state | quit")

    try:
        for raw in sys.stdin:
            parts = raw.strip().split()
            if not parts:
                continue
            command = parts[0].lower()

            if command in ("quit", "exit"):
                break
            if command == "state":
                for button_id in range(1, BUTTON_COUNT + 1):
                    print(f"  {button_id:2d}  {deck.labels[button_id]:<12} {deck.colours[button_id]}")
                continue
            if command == "page" and len(parts) == 2 and parts[1].isdigit():
                deck.page = int(parts[1])
                deck.emit(f"PAGE|{deck.page}")
                continue
            if command in ("press", "release", "tap") and len(parts) == 2 and parts[1].isdigit():
                button_id = int(parts[1])
                if not 1 <= button_id <= BUTTON_COUNT:
                    print("button id must be 1-24")
                    continue
                getattr(deck, command)(button_id)
                continue
            print("unknown command")
    except KeyboardInterrupt:
        pass
    finally:
        deck.stop()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
