# MacroDeck

A 24-button touchscreen macro pad: an **Arduino Uno R4 WiFi** with a Duinotech
XC4630 2.5-inch shield draws the buttons and reports touches over USB serial, and
a PySide6 desktop application stores the configuration and turns each touch into
a **game-controller button**, not a keyboard shortcut.

> **Supported hardware: Arduino Uno R4 WiFi, and Uno R4 Minima.**
> The R4 WiFi is the tested target. The R4 Minima compiles and its HID gamepad
> works; its USB name needs a one-line core patch — see
> [Uno R4 Minima](#uno-r4-minima-supported-with-a-caveat).
> The Uno R3 (ATmega328P) is **not** actively supported. The R3 sketch in
> `arduino/MacroDeck/` is kept for reference and still compiles, but it receives
> no fixes, no new features and no testing, and it cannot provide the HID
> gamepad. Use the R4.

## Status

| Component | State |
|---|---|
| Arduino firmware, R4 WiFi (24 buttons, dynamic pages, HID gamepad, volume fader) | Written, compiles for `arduino:renesas_uno:unor4wifi` (37% flash, 32% RAM). Flashed and exercised on hardware. |
| Arduino firmware, R4 Minima | Compiles for `arduino:renesas_uno:minima` (35% flash, 20% RAM). HID symbols present in the ELF. Not flashed — no Minima on hand. USB name needs `patch_minima.sh`; see below. |
| Arduino firmware, R3 | Reference only. Not supported, not tested. |
| Serial protocol and transport | Written, covered by tests against a pseudo-terminal, and exercised against the real R4. |
| JSON configuration | Written, tested. |
| Desktop application (dashboard, editor, tester, settings) | Written, smoke-tested headless. Not yet driven by hand. |
| Device simulator | Written. Drives the full stack in `test_integration.py`. |
| Packaging | `MacroDeck.app` builds and launches. Unsigned. Windows exe and installer build in CI. |
| Diagnostics (`tools/doctor.py`) | Written and run. |
| Virtual gamepad — macOS | **Working via the R4 firmware**: a real 24-button HID game pad enumerates over USB, verified live. The Python `IOHIDUserDevice` backend is an optional second path and needs Apple's entitlement. |
| Virtual gamepad — Windows | **Not implemented, not tested.** |
| Packaging | `MacroDeck.app` builds and launches. Unsigned. |

## Virtual gamepad: the honest position

This is the requirement that decides the project, so it is stated plainly.

**macOS: working, via the firmware.** The R4 WiFi presents a composite USB
device: CDC serial for the desktop app plus a 24-button HID gamepad for games, on
one cable, with no driver, no entitlement and no second board. The descriptor is
declared in `arduino/MacroDeckR4/MacroDeckR4.ino` and appended from a global
constructor, because USB starts before `setup()` on the R4.

Verified live on this machine (macOS 27.3.0, arm64) with the board connected:

```
Product            = "MacroDeck R4"
Transport          = "USB"
VendorID           = 9025   (0x2341, Arduino)
ProductID          = 109    (0x006D)
PrimaryUsagePage   = 1
PrimaryUsage       = 5      (Game Pad)
MaxInputReportSize = 4      (24 button bits + 8 bits padding)
ReportDescriptor   = 05 01 09 05 a1 01 05 09 19 01 29 18
                     15 00 25 01 75 01 95 18 81 02
                     95 08 81 03 c0
```

That is a real `IOHIDDevice` of usage Game Pad, so games and Discord see a
controller. This is the path that works and it needs nothing from Apple.

Confirmed by a real consumer: Discord's **Custom Keybinds** page lists
`GAMEPAD1` and `GAMEPAD2` as bindable inputs, and binding them to Toggle Mute and
Toggle Deafen makes the touchscreen buttons mute and deafen. Discord only offers
those entries when macOS is delivering gamepad button events, so this is
end-to-end proof rather than an enumeration check.

**macOS: the Python backend is the blocked alternative.** `app/controller/macos.py`
creates a *second*, software-only virtual device with `IOHIDUserDeviceCreate`,
schedules it on a CFRunLoop thread and pushes reports with
`IOHIDUserDeviceHandleReport`. It only works when the process carries the
restricted entitlement `com.apple.developer.hid.virtual.device`. Verified on this
machine: without it the call returns `NULL`, and the backend reports exactly that.
The alternatives are a DriverKit system extension carrying the same restricted
entitlements, or a kext, which is not viable on Apple Silicon. All of them need an
Apple Developer Program membership and Apple approval. Apple's GameController
framework also filters virtual devices, so even an entitled device reaches
SDL/IOKit consumers rather than every game. No code change is needed once the
entitlement is granted. **This path is optional** — the firmware already provides
the gamepad, so the entitlement is only needed if you want a second virtual device
driven from Python.

**Windows: possible, not yet built.** 24 independent buttons cannot be expressed
in XInput (14 buttons maximum), so the target is a HID gamepad. HIDMaestro is the
maintained, user-mode (UMDF2) option and its `HidDescriptorBuilder.AddButtons(24)`
declares exactly this device. ViGEmBus is retired and vJoy is DirectInput-only
and unmaintained. On Windows the R4's own HID gamepad is the simpler route, for
the same reason as macOS.

The application therefore ships a `VirtualGamepad` interface with one backend per
platform. On macOS the Python backend reports the limitation and refuses to
connect; the firmware gamepad is unaffected and keeps working. It never falls back
to keyboard or mouse input.

## Hardware

- **Arduino Uno R4 WiFi** (RA4M1, native USB, HID gamepad over the same cable) — the tested target
- **Arduino Uno R4 Minima** (same RA4M1 and native USB) — supported, with the USB-name caveat below
- Duinotech/Jaycar XC4630 2.5-inch 320x240 resistive touchscreen shield
- USB cable

The R4 is required because it exposes a composite USB device: CDC serial for the
desktop app plus a 24-button HID gamepad for games, on one cable and with no
driver, no entitlement and no second board.

**The Uno R3 is not supported.** It has no native USB, so it cannot present a HID
gamepad, and its 2 KB of RAM cannot hold the page cache. The R3 sketch is kept
only as a reference.

No DFU, no LUFA, no custom USB descriptors on the R3's ATmega16U2. The R4's
existing USB stack is the only transport.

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

The supported sketch is `arduino/MacroDeckR4/MacroDeckR4.ino`, built for
`arduino:renesas_uno:unor4wifi`. Build and flash with verification:

```bash
cd arduino/MacroDeckR4
./flash.sh
```

`flash.sh` compiles, uploads with retries, then checks the board answers over
serial. Quit the desktop app first — it holds the serial port open.

The R4 needs the slviajero MCUFRIEND_kbv fork, which `build.sh` fetches into
`.libraries/` automatically; the stock library has no RA4M1 support and fails
with `#error MCU unsupported`.

### Uno R4 Minima (supported, with a caveat)

The same sketch builds for the Minima:

```bash
cd arduino/MacroDeckR4
./build.sh minima
```

It uses less of both memories than the WiFi build because there is no WiFi stack
to link:

| Target | Flash | RAM |
|---|---|---|
| `unor4wifi` | 98,312 B (37%) | 10,560 B (32%) |
| `minima` | 93,572 B (35%) | 6,556 B (20%) |

The sketch has no WiFi or LED-matrix dependency, both boards share the RA4M1 and
its native USB, and EEPROM length is queried at runtime from the same 8 KB data
flash, so the 48-page limit holds. The HID symbols (`sendHidReport`,
`setHidButton`, `HID()`) are present in the Minima ELF.

**Caveat: the USB name needs a one-line core patch.** This is a defect in the
Arduino core, not in this repo. `build.sh` force-includes `usb_name.h` to set
`USB_NAME "MacroDeck R4"`, but the two variants guard that define differently:

```c
// variants/UNOWIFIR4/pins_arduino.h
#ifndef USB_NAME
#define USB_NAME          "UNO R4 WiFi"
#endif

// variants/MINIMA/pins_arduino.h  (stock)
#define USB_NAME          "UNO R4 Minima"     // no #ifndef guard
```

On the Minima the unguarded define overwrites the override when
`pins_arduino.h` is included afterwards, so the board enumerates as
`UNO R4 Minima`. No warning is emitted, so the build looks clean.

`patch_minima.sh` adds the missing guard:

```bash
cd arduino/MacroDeckR4
./patch_minima.sh            # apply if needed, idempotent
./patch_minima.sh --check    # report only, exit 1 if unguarded
./patch_minima.sh --revert   # restore pins_arduino.h.orig
```

After patching, the Minima ELF contains `MacroDeck R4` and the board enumerates
under that name. Verified by rebuilding and inspecting the ELF for both targets.

This edits the Arduino core, not this repository, so **an Arduino core update
wipes it** — re-run `patch_minima.sh` after updating the `renesas_uno` package.
The script keeps a `pins_arduino.h.orig` backup so `--revert` always works.

`flash.sh` targets the WiFi board only; for a Minima, upload the `build/`
directory with `arduino-cli` and `--fqbn arduino:renesas_uno:minima`.

### Uno R3 (unsupported)

`arduino/MacroDeck/MacroDeck.ino` is kept for reference only. It compiles for
`arduino:avr:uno` but is not maintained, not tested, and cannot provide the HID
gamepad:

```bash
"/Applications/Arduino IDE.app/Contents/Resources/app/lib/backend/resources/arduino-cli" \
  compile --fqbn arduino:avr:uno arduino/MacroDeck
```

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

## Licence

MacroDeck is free software under the **GNU General Public License, version 3**
(`GPL-3.0-only`). The full text is in [`LICENSE`](LICENSE).

You may run, study, share and modify it. If you distribute it, or a modified
version, you must pass on the same freedoms and make the source available under
GPLv3. There is no warranty.

This replaces the earlier MIT licence. MIT is GPLv3-compatible, so the existing
history and any MIT-licensed copies already taken remain valid; everything from
this commit onward is GPLv3.

Third-party components keep their own licences and are compatible with GPLv3:
Qt/PySide6 (LGPL-3.0), pyserial (BSD), the Arduino `renesas_uno` core (MIT), and
MCUFRIEND_kbv with Adafruit GFX and TouchScreen (BSD). PyInstaller is GPLv2 with
an exception that permits building non-free programs, so it does not affect the
bundle's licence.

Per-component copyrights, versions and full licence texts are in
[`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md), with the texts themselves in
[`LICENSES/`](LICENSES). Both ship inside the macOS bundle and the Windows
installer.
