"""Serial transport for the Arduino.

The port is owned by a worker thread; the GUI thread only ever posts lines to a
queue. Detection probes candidate ports by opening them and waiting for READY or
PONG, so a wrong port is never mistaken for a MacroDeck.
"""

from __future__ import annotations

import queue
import time
from dataclasses import dataclass

import serial
import serial.tools.list_ports
from PySide6.QtCore import QObject, QThread, QTimer, Signal

from .protocol import (
    BAUD_RATE,
    Event,
    LineDecoder,
    PongEvent,
    ReadyEvent,
    encode_ping,
    encode_sync,
    parse_line,
)

ARDUINO_VIDS = {0x2341, 0x2A03, 0x1A86, 0x0403, 0x10C4, 0x1B4F, 0x239A, 0x03EB}
PROBE_TIMEOUT = 3.0
HEARTBEAT_INTERVAL_MS = 2000
SILENCE_TIMEOUT = 6.0
# A port just closed by probe_port() can still be held by the OS for a moment,
# so opening it again is retried a few times before the link is given up.
OPEN_ATTEMPTS = 6
OPEN_RETRY_DELAY = 0.25


@dataclass(frozen=True)
class PortInfo:
    device: str
    description: str
    vid: int | None
    pid: int | None

    @property
    def likely_arduino(self) -> bool:
        if self.vid in ARDUINO_VIDS:
            return True
        text = f"{self.device} {self.description}".lower()
        return any(token in text for token in ("arduino", "usbmodem", "usbserial", "ch340", "ch341", "ftdi"))

    def label(self) -> str:
        marker = " *" if self.likely_arduino else ""
        return f"{self.device} — {self.description}{marker}"


def list_ports() -> list[PortInfo]:
    ports = []
    for port in serial.tools.list_ports.comports():
        ports.append(
            PortInfo(
                device=port.device,
                description=port.description or "unknown",
                vid=port.vid,
                pid=port.pid,
            )
        )
    ports.sort(key=lambda p: (not p.likely_arduino, p.device))
    return ports


def probe_port(device: str, timeout: float = PROBE_TIMEOUT, should_stop=None) -> ReadyEvent | None:
    """Open a port and look for a MacroDeck handshake. Returns None if absent."""
    decoder = LineDecoder()
    deadline = time.monotonic() + timeout

    try:
        with serial.Serial(device, BAUD_RATE, timeout=0.1, write_timeout=0.5) as port:
            port.reset_input_buffer()
            port.write((encode_ping() + "\n").encode("ascii"))

            while time.monotonic() < deadline:
                if should_stop is not None and should_stop():
                    return None
                chunk = port.read(64)
                if not chunk:
                    continue
                for line in decoder.feed(chunk):
                    event = parse_line(line)
                    if isinstance(event, ReadyEvent):
                        return event
                    if isinstance(event, PongEvent):
                        return ReadyEvent()
    except (serial.SerialException, OSError, ValueError):
        return None

    return None


class _SerialWorker(QThread):
    opened = Signal(str)
    closed = Signal(str)
    received = Signal(list)

    def __init__(self, device: str, baud: int) -> None:
        super().__init__()
        self.device = device
        self.baud = baud
        self._outbox: queue.Queue[str] = queue.Queue()
        self._stop = False

    def submit(self, line: str) -> None:
        self._outbox.put(line)

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        decoder = LineDecoder()

        # Opening immediately after probe_port() closed the same handle can fail
        # with PermissionError on Windows, because the previous handle is not
        # released yet. Retry briefly instead of dropping the link for good.
        port = None
        last_error: Exception | None = None
        for attempt in range(OPEN_ATTEMPTS):
            try:
                port = serial.Serial(self.device, self.baud, timeout=0.05, write_timeout=0.5)
                break
            except (serial.SerialException, OSError, ValueError) as error:
                last_error = error
                if self._stop or attempt == OPEN_ATTEMPTS - 1:
                    break
                time.sleep(OPEN_RETRY_DELAY)

        if port is None:
            self.closed.emit(f"could not open {self.device}: {last_error}")
            return

        self.opened.emit(self.device)

        try:
            while not self._stop:
                while True:
                    try:
                        line = self._outbox.get_nowait()
                    except queue.Empty:
                        break
                    port.write((line + "\n").encode("ascii", errors="replace"))

                chunk = port.read(64)
                if chunk:
                    lines = decoder.feed(chunk)
                    if lines:
                        self.received.emit(lines)
        except (serial.SerialException, OSError) as error:
            self.closed.emit(f"serial link lost: {error}")
        finally:
            try:
                port.close()
            except (serial.SerialException, OSError):
                pass


class _DetectWorker(QThread):
    found = Signal(str, object)
    finished_scan = Signal()

    def __init__(self, devices: list[str]) -> None:
        super().__init__()
        self.devices = devices

    def run(self) -> None:
        try:
            for device in self.devices:
                if self.isInterruptionRequested():
                    break
                ready = probe_port(device, should_stop=self.isInterruptionRequested)
                if ready is not None:
                    self.found.emit(device, ready)
                    return
        finally:
            # Always report completion, including the early return above.
            # Without this the owner keeps a finished thread alive and the next
            # scan replaces it, which can destroy a QThread that is still
            # stopping and abort the process.
            self.finished_scan.emit()


class SerialLink(QObject):
    connected = Signal(str, object)
    disconnected = Signal(str)
    event = Signal(object)
    log = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._worker: _SerialWorker | None = None
        self._detector: _DetectWorker | None = None
        self._port: str | None = None
        self._open = False
        self._last_rx = 0.0
        self._auto = False
        self._baud = BAUD_RATE

        self._heartbeat = QTimer(self)
        self._heartbeat.setInterval(HEARTBEAT_INTERVAL_MS)
        self._heartbeat.timeout.connect(self._tick)

        self._scan_timer = QTimer(self)
        self._scan_timer.setInterval(2000)
        self._scan_timer.timeout.connect(self.start_detection)

    @property
    def port(self) -> str | None:
        return self._port

    @property
    def is_connected(self) -> bool:
        return self._open and self._worker is not None and self._worker.isRunning()

    @property
    def baud(self) -> int:
        return self._baud

    def set_baud(self, baud: int) -> None:
        self._baud = int(baud)

    def set_auto_connect(self, enabled: bool) -> None:
        self._auto = bool(enabled)
        if self._auto and not self.is_connected:
            self._scan_timer.start()
            self.start_detection()
        elif not self._auto:
            self._scan_timer.stop()

    def start_detection(self) -> None:
        if self.is_connected:
            return

        detector = self._detector
        if detector is not None:
            if detector.isRunning():
                return
            # Retire the finished thread before replacing it. Dropping the last
            # reference to a QThread that has not fully stopped aborts the
            # process with "Destroyed while thread is still running".
            self._detector = None
            detector.wait(1000)
            detector.deleteLater()

        devices = [p.device for p in list_ports()]
        if not devices:
            return

        self._detector = _DetectWorker(devices)
        self._detector.found.connect(self._on_detected)
        # Bind the completion signal to this exact worker. A late signal from a
        # superseded scan must not clear or delete the newer, running one.
        self._detector.finished_scan.connect(
            lambda d=self._detector: self._on_scan_finished(d)
        )
        self._detector.start()

    def _on_detected(self, device: str, ready: object) -> None:
        self.log.emit(f"detected MacroDeck on {device}")
        self.connect_port(device, ready)

    def _on_scan_finished(self, detector: "_DetectWorker | None" = None) -> None:
        if detector is None:
            detector = self._detector
        if detector is None:
            return

        if detector is not self._detector:
            # Superseded by a newer scan. Retire this one, but leave the
            # current detector alone: deleting a running QThread aborts.
            detector.wait(1000)
            detector.deleteLater()
            return

        self._detector = None
        detector.wait(1000)
        detector.deleteLater()

    def connect_port(self, device: str, ready: object | None = None) -> None:
        self.disconnect(notify=False)

        worker = _SerialWorker(device, self._baud)
        worker.opened.connect(self._on_opened)
        worker.closed.connect(self._on_closed)
        worker.received.connect(self._on_lines)
        self._worker = worker
        self._port = device
        self._open = False
        self._last_rx = time.monotonic()
        worker.start()

        if ready is not None:
            QTimer.singleShot(0, lambda: self.connected.emit(device, ready))

    def disconnect(self, notify: bool = True) -> None:
        worker = self._worker
        was_open = self._open
        self._worker = None
        self._port = None
        self._open = False
        self._heartbeat.stop()

        if worker is not None:
            worker.stop()
            if not worker.wait(1500):
                worker.terminate()
                worker.wait(500)

        if notify and was_open:
            self.disconnected.emit("disconnected")

    def send(self, line: str) -> bool:
        if self._worker is None:
            return False
        self._worker.submit(line)
        return True

    def shutdown(self) -> None:
        """Stop every thread. Safe to call more than once."""
        self._auto = False
        self._scan_timer.stop()
        self._heartbeat.stop()

        detector = self._detector
        self._detector = None
        if detector is not None:
            detector.requestInterruption()
            detector.wait(4000)

        self.disconnect()

    def _on_opened(self, device: str) -> None:
        self._open = True
        self._last_rx = time.monotonic()
        self._heartbeat.start()
        self.log.emit(f"port open: {device}")

        # The board only announces READY at boot and on SYNC. Ask for it now,
        # otherwise a board that booted before the port opened never reports in.
        self.send(encode_sync())

    def _on_closed(self, reason: str) -> None:
        was_connected = self._worker is not None
        self._worker = None
        self._port = None
        self._open = False
        self._heartbeat.stop()
        if was_connected:
            self.disconnected.emit(reason)

    def _on_lines(self, lines: list) -> None:
        self._last_rx = time.monotonic()
        for line in lines:
            event = parse_line(line)
            self.event.emit(event)
            if isinstance(event, ReadyEvent):
                self.connected.emit(self._port or "", event)

    def _tick(self) -> None:
        if self._worker is None:
            self._heartbeat.stop()
            return

        if time.monotonic() - self._last_rx > SILENCE_TIMEOUT:
            self.log.emit("no data from Arduino; dropping the link")
            self.disconnect()
            self.disconnected.emit("Arduino stopped responding")
            return

        self.send(encode_ping())
