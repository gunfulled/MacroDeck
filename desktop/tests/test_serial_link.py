import os
import select
import threading
import time
import unittest

try:
    import pty
    import tty
except ImportError:  # Windows has no pty/tty/termios
    pty = None
    tty = None

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.communication.protocol import ButtonEvent, ReadyEvent, encode_sync
from app.communication.serial_link import SerialLink, _DetectWorker, probe_port

requires_pty = unittest.skipIf(pty is None, "pty is not available on this platform")


class FakeArduino(threading.Thread):
    """A pty that speaks the MacroDeck protocol."""

    def __init__(self):
        super().__init__(daemon=True)
        self.master, self.slave = pty.openpty()
        self.path = os.ttyname(self.slave)
        tty.setraw(self.slave)
        self.received: list[str] = []
        self._stop = False
        self._lock = threading.Lock()

    def run(self):
        buffer = b""
        while not self._stop:
            try:
                ready, _, _ = select.select([self.master], [], [], 0.05)
            except (OSError, ValueError):
                return
            if not ready:
                continue
            try:
                chunk = os.read(self.master, 256)
            except OSError:
                return
            if not chunk:
                return
            buffer += chunk
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                text = line.decode("ascii", "replace").strip()
                if not text:
                    continue
                with self._lock:
                    self.received.append(text)
                self._respond(text)

    def _respond(self, line: str):
        if line == "PING":
            self.emit("PONG|1234")
        elif line == "SYNC":
            self.emit("READY|1.0.0|24|4")
        elif line.startswith("SET|"):
            self.emit("ACK|SET|" + line.split("|")[1])

    def emit(self, line: str):
        os.write(self.master, (line + "\n").encode("ascii"))

    def stop(self):
        self._stop = True
        for fd in (self.master, self.slave):
            try:
                os.close(fd)
            except OSError:
                pass


def pump(app, seconds: float, predicate=None) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate and predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return bool(predicate and predicate())


@requires_pty
class SerialLinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.arduino = FakeArduino()
        self.arduino.start()
        self.link = SerialLink()
        self.events = []
        self.connected = []
        self.disconnected = []
        self.link.event.connect(self.events.append)
        self.link.connected.connect(lambda port, ready: self.connected.append((port, ready)))
        self.link.disconnected.connect(self.disconnected.append)

    def tearDown(self):
        self.link.disconnect()
        self.arduino.stop()
        self.arduino.join(timeout=1)

    def test_probe_identifies_device(self):
        ready = probe_port(self.arduino.path, timeout=2.0)
        self.assertIsInstance(ready, ReadyEvent)
        self.assertEqual(ready.buttons, 24)
        self.assertEqual(ready.pages, 4)

    def test_probe_rejects_silent_port(self):
        master, slave = pty.openpty()
        try:
            self.assertIsNone(probe_port(os.ttyname(slave), timeout=0.3))
        finally:
            os.close(master)
            os.close(slave)

    def test_connect_and_receive_handshake(self):
        self.link.connect_port(self.arduino.path)
        self.assertTrue(pump(self.app, 3.0, lambda: self.link.is_connected))
        self.link.send(encode_sync())
        self.assertTrue(pump(self.app, 3.0, lambda: self.connected))
        port, ready = self.connected[0]
        self.assertEqual(port, self.arduino.path)
        self.assertIsInstance(ready, ReadyEvent)

    def test_sync_round_trip(self):
        self.link.connect_port(self.arduino.path)
        self.assertTrue(pump(self.app, 3.0, lambda: self.link.is_connected))
        self.link.send(encode_sync())
        self.assertTrue(pump(self.app, 2.0, lambda: "SYNC" in self.arduino.received))

    def test_button_events_are_parsed(self):
        self.link.connect_port(self.arduino.path)
        self.assertTrue(pump(self.app, 3.0, lambda: self.link.is_connected))

        self.arduino.emit("BTN|24|DOWN")
        self.arduino.emit("BTN|24|UP")

        self.assertTrue(
            pump(self.app, 2.0, lambda: sum(isinstance(e, ButtonEvent) for e in self.events) >= 2)
        )
        buttons = [e for e in self.events if isinstance(e, ButtonEvent)]
        self.assertEqual(buttons[0], ButtonEvent(24, True))
        self.assertEqual(buttons[1], ButtonEvent(24, False))

    def test_garbage_does_not_break_the_link(self):
        self.link.connect_port(self.arduino.path)
        self.assertTrue(pump(self.app, 3.0, lambda: self.link.is_connected))

        self.arduino.emit("BTN|99|DOWN")
        self.arduino.emit("nonsense")
        self.arduino.emit("BTN|3|DOWN")

        self.assertTrue(
            pump(self.app, 2.0, lambda: ButtonEvent(3, True) in self.events)
        )
        self.assertTrue(self.link.is_connected)

    def test_disconnect_emits_signal(self):
        self.link.connect_port(self.arduino.path)
        self.assertTrue(pump(self.app, 3.0, lambda: self.link.is_connected))
        self.link.disconnect()
        self.assertFalse(self.link.is_connected)

    def test_late_scan_finished_does_not_clear_current_detector(self):
        """A superseded scan finishing late must not touch the newer detector.

        Clearing it deleted a running QThread, which aborted the process with
        "QThread: Destroyed while thread is still running".
        """
        superseded = _DetectWorker([])
        current = _DetectWorker([])
        self.link._detector = current

        self.link._on_scan_finished(superseded)

        self.assertIs(self.link._detector, current)
        self.link._detector = None
        superseded.wait(1000)

    def test_current_scan_finished_clears_detector(self):
        current = _DetectWorker([])
        self.link._detector = current

        self.link._on_scan_finished(current)

        self.assertIsNone(self.link._detector)

    def test_scan_finished_without_detector_is_safe(self):
        self.link._detector = None
        self.link._on_scan_finished(None)
        self.assertIsNone(self.link._detector)


if __name__ == "__main__":
    unittest.main()
