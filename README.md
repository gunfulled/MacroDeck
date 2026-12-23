# MacroDeck

A 24-button touchscreen macro pad: an Arduino Uno R3 with a Duinotech XC4630
2.5-inch shield draws the buttons and reports touches over USB serial, and a
PySide6 desktop application stores the configuration and turns each touch into a
**game-controller button**, not a keyboard shortcut.

## Status

| Component | State |
|---|---|
| Arduino firmware (24 buttons, 4 pages, serial protocol) | Written, compiles for `arduino:avr:uno` (75% flash, 54% RAM). Not yet run on hardware. |
| Serial protocol and transport | Written, covered by tests against a pseudo-terminal. Not yet run against the real Uno. |
| JSON configuration | Written, tested. |
| Desktop application (dashboard, editor, tester, settings) | Written, smoke-tested headless. Not yet driven by hand. |
| Device simulator | Written. Drives the full stack in `test_integration.py`. |
| Packaging | `MacroDeck.app` builds and launches (98 MB). Unsigned. |
| Diagnostics (`tools/doctor.py`) | Written and run. |
| Virtual gamepad — macOS | IOHIDUserDevice backend implemented. Blocked until Apple grants `com.apple.developer.hid.virtual.device`. |
| Virtual gamepad — Windows | **Not implemented, not tested.** |
| Packaging | `MacroDeck.app` builds and launches. Unsigned. |

## Virtual gamepad: the honest position

This is the requirement that decides the project, so it is stated plainly.

**macOS: implemented, blocked on one Apple entitlement.** `app/controller/macos.py`
is a real backend: it builds a 24-button HID gamepad report descriptor, creates
the device with `IOHIDUserDeviceCreate`, schedules it on a CFRunLoop thread and
pushes input reports with `IOHIDUserDeviceHandleReport`. It only works when the
process carries the restricted entitlement
`com.apple.developer.hid.virtual.device`. Verified on this machine (macOS 27.2.1,
arm64): without it the call returns `NULL`, and the backend reports exactly that.
The alternatives are a DriverKit system extension carrying the same restricted
entitlements, or a kext, which is not viable on Apple Silicon. All of them need
an Apple Developer Program membership and Apple approval. Apple's GameController
framework also filters virtual devices, so even an entitled device reaches
SDL/IOKit consumers rather than every game. No code change is needed once the
entitlement is granted.

**Windows: possible, not yet built.** 24 independent buttons cannot be expressed
in XInput (14 buttons maximum), so the target is a HID gamepad. HIDMaestro is the
maintained, user-mode (UMDF2) option and its `HidDescriptorBuilder.AddButtons(24)`
declares exactly this device. ViGEmBus is retired and vJoy is DirectInput-only
and unmaintained.

The application therefore ships a `VirtualGamepad` interface with one backend per
platform. On macOS the backend reports the limitation and refuses to connect. It
never falls back to keyboard or mouse input.

## Hardware

- Arduino Uno R3 (ATmega328P, ATmega16U2 USB bridge, stock firmware untouched)
- Duinotech/Jaycar XC4630 2.5-inch 320x240 resistive touchscreen shield
- USB cable

No DFU, no LUFA, no custom USB descriptors. The Uno's existing USB serial is the
only transport.

## Layout

```
MacroDeck/
├── arduino/MacroDeck/MacroDeck.ino   firmware
├── desktop/
│   ├── main.py                       entry point
│   ├── requirements.txt
│   ├── app/
│   │   ├── communication/            protocol + serial transport
│   │   ├── config/                   model, validation, persistence
│   │   ├── controller/               VirtualGamepad + per-OS backends
│   │   └── ui/                       dashboard, editor, tester, settings
│   ├── tools/
│   │   ├── simulator.py              fake deck over a pty, no hardware needed
│   │   ├── doctor.py                 environment diagnostics
│   │   └── make_icon.py              generates the app icon
│   ├── packaging/                    PyInstaller spec, entitlements, build scripts
│   └── tests/                        76 tests
├── config/default_config.json
├── docs/
│   ├── README.md                     architecture and protocol reference
│   └── ENTITLEMENT.md                the Apple request, ready to file
└── mac_app/                          superseded keyboard-shortcut prototype
```

`mac_app/` is the earlier prototype that sent key presses through `pynput`. It is
kept only for reference and is not used by the new application.

## Quick start

The virtual environment already exists at `.venv`.

```bash
cd desktop
../.venv/bin/python main.py
```

Run the tests:

```bash
cd desktop
../.venv/bin/python -m unittest discover -s tests -t .
```

Check the environment:

```bash
cd desktop
../.venv/bin/python tools/doctor.py
```

### Try it without hardware

The simulator speaks the same protocol as the firmware over a pseudo-terminal, so
the whole application can be exercised today:

```bash
cd desktop
../.venv/bin/python tools/simulator.py
```

It prints a device path such as `/dev/ttys004`. In MacroDeck, open **Settings**,
pick that port, click **Connect**, then type `press 3` in the simulator to see
button 3 light up on the dashboard and in the controller tester.

## Packaging

```bash
cd desktop
./packaging/build_macos.sh          # produces dist/MacroDeck.app
```

Signing is optional. Without `MACRODECK_SIGN_IDENTITY` the build is unsigned and
the virtual gamepad reports the missing entitlement, which is expected. With a
Developer ID identity that carries the entitlement, the backend activates.

Windows:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
```

## Firmware

Open `arduino/MacroDeck/MacroDeck.ino` in Arduino IDE, select **Arduino Uno** and
the board's port, and upload. Or from a terminal:

```bash
"/Applications/Arduino IDE.app/Contents/Resources/app/lib/backend/resources/arduino-cli" \
  compile --fqbn arduino:avr:uno arduino/MacroDeck
```

Required libraries: MCUFRIEND_kbv, Adafruit GFX, Adafruit TouchScreen.

If the display stays white, enable `SUPPORT_8230` in `MCUFRIEND_kbv.cpp` as the
Jaycar manual describes, then restart the IDE. If touch is offset, adjust
`TS_LEFT`, `TS_RIGHT`, `TS_TOP` and `TS_BOTTOM` in the sketch.

## Configuration

Stored as JSON at `~/Library/Application Support/MacroDeck/config.json` on macOS
and `%APPDATA%\MacroDeck\config.json` on Windows. Writes are atomic. A corrupt
file is copied aside as `config.corrupt-<timestamp>.json` and replaced with
defaults, so nothing is silently lost.

## Protocol

Line based, ASCII, newline terminated, 115200 baud, 96-byte maximum.

Arduino to desktop:

```
READY|1.1.0|24|4
LCD_ID|0x9341
BTN|1|DOWN
BTN|1|UP
PAGE|2
ACK|SET|1
ERR|SET|malformed
PONG|1234
```

Desktop to Arduino:

```
PAGE|1
SET|1|Example|FF0000
SYNC
PING
```

Full details, including validation rules and the reconnect behaviour, are in
`docs/README.md`.
