"""Drive the real window against the simulator and check page management."""

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

from app.ui.main_window import MainWindow
from tools.simulator import SimulatedDeck

deck = SimulatedDeck()
deck.start()
app = QApplication([])
window = MainWindow(Path("/tmp/md_pages_sim.json"))
window.resize(1180, 820)
window.show()
app.processEvents()

window.link.connect_port(deck.path)

deadline = time.time() + 10
while time.time() < deadline and not window.link.is_connected:
    app.processEvents()
    time.sleep(0.05)

print("connected:", window.link.is_connected, flush=True)
print("label:", window.page_label.text(), flush=True)

window.add_page()
for _ in range(200):
    app.processEvents()
    time.sleep(0.02)

print("after add:", window.page_label.text(), flush=True)
print("pages:", window.config.pages, "buttons:", len(window.config.buttons), flush=True)

received = list(deck.received)
print("received count:", len(received), flush=True)
print("first lines:", received[:6], flush=True)
print("sent PAGES|5:", "PAGES|5" in received, flush=True)
print("sent SET|25:", any(line.startswith("SET|25|") for line in received), flush=True)
print("sim page_count:", deck.page_count, flush=True)

window.remove_page()
for _ in range(40):
    app.processEvents()
    time.sleep(0.02)

print("after remove:", window.page_label.text(), flush=True)
print("sent PAGES|4:", "PAGES|4" in deck.received, flush=True)

window.close()
sys.stdout.flush()
os._exit(0)
