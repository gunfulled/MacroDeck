# MacroDeck architecture

Supported hardware: **Arduino Uno R4 WiFi** only. The Uno R3 sketch is kept for
reference and is not maintained; it cannot provide the HID gamepad.

## Layers

```
Arduino firmware  ──USB serial──  SerialLink  ──events──  MainWindow
   (draws, reads touch)          (QThread)                  │
                                                            ├── DeckConfig (JSON)
                                                            └── ControllerManager
                                                                     │
                                                              VirtualGamepad
                                                              ├── MacOSGamepad   (unavailable)
                                                              ├── WindowsGamepad (not implemented)
                                                              └── NullGamepad    (no-op, for tests)
```

Each layer is independent. The firmware knows nothing about controllers, the
controller layer knows nothing about serial, and the UI knows nothing about
either beyond the events they emit.

## Serial protocol

115200 baud, ASCII, `\n` terminated, 96 bytes maximum per line. `\r` is ignored.

### Arduino to desktop

| Message | Meaning |
|---|---|
| `READY\|<firmware>\|<buttons>\|<pages>` | Boot or `SYNC` handshake, e.g. `READY\|1.1.0\|24\|4` |
| `LCD_ID\|0x9341` | Display controller reported by `readID()` |
| `LCD_ERROR\|<detail>` | Display did not initialise; serial stays alive |
| `BTN\|<id>\|DOWN` / `BTN\|<id>\|UP` | Touch press and release, `id` 1-24 |
| `PAGE\|<n>` | Page changed on the device, `n` 1-4 |
| `ACK\|SET\|<id>` | Button configuration applied |
| `ERR\|<code>\|<detail>` | Rejected command |
| `PONG\|<millis>` | Reply to `PING` |

### Desktop to Arduino

| Message | Meaning |
|---|---|
| `PAGE\|<n>` | Show page `n` |
| `SET\|<id>\|<label>\|<RRGGBB>` | Set label (max 12 chars) and colour |
| `SYNC` | Redraw everything and reply `READY` |
| `PING` | Liveness check, replies `PONG` |

### Validation

- Incoming lines are decoded byte by byte. Non-printable bytes and lines longer
  than the limit are discarded **up to the next newline**, never truncated, so a
  partial command can never execute.
- `BTN` ids outside 1-24, unknown states, and out-of-range pages parse to
  `UnknownEvent` and are ignored.
- `SET` rejects a wrong id, a missing field, or a colour that is not six hex
  digits, and answers `ERR` instead of corrupting the button table.
- Labels are stripped of control characters and `|` (replaced with `/`) and
  truncated to 12 characters on both sides.

### Connection handling

- Detection probes each candidate port by opening it and waiting up to 3 s for
  `READY` or `PONG`. A port that stays silent is not a MacroDeck.
- Opening the port asserts DTR, which resets the Uno, so `READY` arrives about
  1.5 s later. That is expected, not an error.
- A `PING` is sent every 2 s. Six seconds of silence drops the link and emits
  `disconnected`, which releases every virtual button.
- Auto-connect rescans every 2 s while disconnected, so unplugging and replugging
  the Uno recovers without user action.
- The port name is never assumed; it is rediscovered each time.

## Controller layer

`VirtualGamepad` defines `connect`, `disconnect`, `press_button`,
`release_button`, `release_all` and an abstract `_write_state(pressed)` that
receives the **full** pressed set. Sending full state rather than deltas means a
dropped message cannot leave a button stuck.

`ControllerManager` owns the backend, refuses button events while disconnected,
and calls `release_all()` on serial disconnect, on backend failure and on exit.

### macOS

`app/controller/macos.py` implements the backend with ctypes over IOKit:
`IOHIDUserDeviceCreate` with a 24-button gamepad report descriptor, scheduled on a
dedicated CFRunLoop thread, reports pushed with `IOHIDUserDeviceHandleReport`.

`IOHIDUserDeviceCreate` returns `NULL` without the restricted entitlement
`com.apple.developer.hid.virtual.device`. Verified on macOS 27.2.1 arm64. The
backend reports this and raises `GamepadUnavailable`; it does not fall back to
keyboard input. Granting the entitlement requires no code change.

### Windows

Not implemented. 24 buttons exceed XInput's 14, so the target is a HID gamepad
built with HIDMaestro's `HidDescriptorBuilder.AddButtons(24)`. The SDK is C#, so
the integration is either pythonnet or a reimplementation of its shared-memory
protocol. Neither has been written or tested.

## Configuration

`DeckConfig` holds 24 `Button` records. `from_dict` fills missing buttons,
rejects out-of-range and duplicate ids, and normalises labels and colours,
returning a list of warnings the UI shows in the status bar. `save_config` writes
to a temporary file, fsyncs, then renames, so a crash mid-write cannot corrupt
the file.

## Tests

94 tests, no hardware required:

- `test_protocol.py` — framing, overflow, garbage, every message type, encoders.
- `test_config.py` — sanitising, round trip, missing file, corrupt file, bad ids.
- `test_controller.py` — press/release state, idempotency, release_all, manager.
- `test_serial_link.py` — real serial transport against a pseudo-terminal.
- `test_ui_smoke.py` — window construction, page navigation, editor apply,
  button events reaching the tester, disconnect releasing everything, and that
  an edit or a press restyles only the affected button.
- `test_macos_backend.py` — descriptor shape, truthful availability, and that
  connect either works or names the missing entitlement.
- `test_integration.py` — the simulator driving the real stack: handshake,
  configuration reaching the device, full sync, page changes, single and
  simultaneous presses, disconnect releasing everything, reconnect after restart.

```bash
cd desktop
../.venv/bin/python -m unittest discover -s tests -t .
```

## Tools

| Tool | Purpose |
|---|---|
| `tools/simulator.py` | A fake deck on a pty speaking the real protocol, so the app runs without hardware. Commands: `press N`, `release N`, `tap N`, `page N`, `state`. |
| `tools/doctor.py` | One line per check: Python, PySide6, pyserial, controller backend, configuration, serial ports, and whether a MacroDeck answers. |
| `tools/make_icon.py` | Draws the icon and assembles `MacroDeck.icns` with `iconutil`. |

## Packaging

`packaging/MacroDeck.spec` builds a windowed app with PyInstaller. On macOS it
produces `dist/MacroDeck.app`; on Windows `dist/MacroDeck/MacroDeck.exe`.

### Windows: double-click

On a Windows machine, open `desktop\packaging\` and double-click
**`build_windows.bat`**. It finds Python, installs what is missing, builds the
exe, and builds the installer when Inno Setup 6 is present. It pauses at the end
so the result stays on screen, and it explains what to install if Python is
missing. No PowerShell and no command line needed.

Output:

```
dist\MacroDeck\MacroDeck.exe                      portable app
dist\installer\MacroDeck-Setup-0.1.0.exe          single-file installer
```

The installer is per-user: it installs to `%LOCALAPPDATA%\Programs\MacroDeck`
and never asks for administrator approval. Double-click, Next, done. It warns if
HIDMaestro is absent rather than blocking, because the deck works without it and
only controller output needs it.

### Windows: automated build

`.github/workflows/windows.yml` builds on `windows-latest` and uploads the
installer and the portable folder as artifacts. Trigger it from the Actions tab,
or push a `v*` tag to attach the installer to a release. Nobody has to run a
build script by hand.

### macOS

```bash
cd desktop
./packaging/build_macos.sh
```

`packaging/entitlements.plist` carries `com.apple.developer.hid.virtual.device`.
The build script applies it only when `MACRODECK_SIGN_IDENTITY` names a Developer
ID identity that holds the entitlement; otherwise the build is unsigned and the
backend reports the missing entitlement. See `docs/ENTITLEMENT.md`.
