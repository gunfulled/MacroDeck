# Requesting the macOS virtual HID entitlement

MacroDeck's macOS gamepad backend is complete. The only thing missing is Apple's
permission to create a virtual HID device. This page is the request you file.

## What to ask for

- **Entitlement:** `com.apple.developer.hid.virtual.device`
- **Where:** Apple Developer portal → Certificates, Identifiers & Profiles →
  Capability Requests
- **Requires:** a paid Apple Developer Program membership
- **Also needed:** a Developer ID Application certificate to sign the build

## Suggested request text

> MacroDeck is a DIY accessibility and productivity input device. An Arduino Uno
> reads a 24-button resistive touchscreen and reports presses over USB serial to
> a companion macOS application. The application must present those 24 buttons to
> games and applications as a standard HID gamepad so that users can bind them
> inside the game's own controller settings.
>
> The application creates the device in user space with
> `IOHIDUserDeviceCreate`, using a 24-button Game Pad report descriptor
> (Usage Page Generic Desktop, Usage Game Pad, 24 one-bit button fields plus
> padding). No kernel extension is involved and no system extension is installed.
>
> The entitlement `com.apple.developer.hid.virtual.device` is required for
> `IOHIDUserDeviceCreate` to succeed. Without it the call returns NULL.
>
> The device is created only while the application is running, is destroyed when
> it exits, and never reads or modifies input from any other device. The
> application does not emulate a keyboard or pointing device.

## After approval

1. Add the entitlement to the app's provisioning profile.
2. Build and sign:

   ```bash
   MACRODECK_SIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)" \
       ./packaging/build_macos.sh
   ```

3. Confirm the backend now reports available:

   ```bash
   cd desktop && ../.venv/bin/python tools/doctor.py
   ```

   `controller  macos-iohid  ok` means the device was created.

No source change is needed. `app/controller/macos.py` already builds the
descriptor, creates the device, schedules it on a CFRunLoop thread and pushes
reports.

## If approval does not come

There is no supported workaround, and this project will not fake one:

- A kext is not viable on Apple Silicon.
- A DriverKit system extension needs the same restricted entitlements plus user
  approval in System Settings.
- Karabiner's virtual HID device is keyboard and pointing device only; it has no
  gamepad collection (pqrs-org/Karabiner-DriverKit-VirtualHIDDevice issue #22).
- `foohid` and similar kext-based projects are dead on Apple Silicon.

The application keeps working for configuration, synchronisation and the
controller tester. It reports the missing entitlement in Settings and refuses to
claim a controller exists.
