# Third-party notices

MacroDeck is licensed under GPL-3.0-only (see [`LICENSE`](LICENSE)). It uses the
third-party components listed here. Each keeps its own licence; all are
compatible with GPLv3.

Full licence texts live in [`LICENSES/`](LICENSES):

| File | Covers |
|---|---|
| [`LICENSES/GPL-3.0.txt`](LICENSES/GPL-3.0.txt) | MacroDeck itself, and the GPL arm of Qt |
| [`LICENSES/LGPL-3.0.txt`](LICENSES/LGPL-3.0.txt) | Qt / PySide6 / shiboken6 |

Versions below are the ones actually pinned and shipped, not ranges.

---

## Qt for Python: PySide6, PySide6-Essentials, PySide6-Addons, shiboken6

```
Version:  6.12.1
Licence:  LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only
Copyright (C) The Qt Company Ltd.
          Copyright (C) 2013-2025 The PySide project contributors
Project:  https://www.qt.io/qt-for-python
```

MacroDeck uses the **LGPL-3.0** arm. The Qt libraries are shipped unmodified and
dynamically linked, as 72 separate frameworks under
`MacroDeck.app/Contents/Frameworks/PySide6/Qt/lib/` (and as DLLs beside
`MacroDeck.exe` on Windows). No Qt source has been patched.

Under LGPL-3.0 you may replace these libraries with your own builds. The full
text is in [`LICENSES/LGPL-3.0.txt`](LICENSES/LGPL-3.0.txt); it incorporates the
GPL-3.0 terms by reference, which are in
[`LICENSES/GPL-3.0.txt`](LICENSES/GPL-3.0.txt).

Note on code signing: the macOS bundle is ad-hoc signed. Replacing a framework
inside it invalidates that signature, so re-sign with `codesign --force --deep
--sign - MacroDeck.app` after substituting libraries.

## pyserial

```
Version:  3.5
Licence:  BSD-3-Clause
Copyright (c) 2001-2020 Chris Liechti <cliechti@gmx.net>
Project:  https://github.com/pyserial/pyserial
```

Redistribution and use in source and binary forms, with or without modification,
are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.
2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.
3. The name of the author may not be used to endorse or promote products derived
   from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE AUTHOR "AS IS" AND ANY EXPRESS OR IMPLIED
WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT
SHALL THE AUTHOR BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL,
EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT
OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT,
STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY
OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH
DAMAGE.

## PyInstaller

```
Version:  6.22.3
Licence:  GPL-2.0-or-later WITH a special exception
Project:  https://pyinstaller.org
```

Build tool only; it is not linked into or shipped with the bundle. Its exception
permits using PyInstaller to build and distribute programs under other licences,
including proprietary ones, so it places no condition on MacroDeck's output.

---

## Arduino core: renesas_uno

```
Version:  1.6.0
Licence:  MIT
Copyright (c) 2022-2023 Arduino SA
Project:  https://github.com/arduino/ArduinoCore-renesas
```

Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files (the "Software"), to deal in the
Software without restriction, including without limitation the rights to use,
copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the
Software, and to permit persons to whom the Software is furnished to do so,
subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS
FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN
AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## MCUFRIEND_kbv (slviajero fork)

```
Version:  3.1.0-Beta
Licence:  BSD (Adafruit GFX) + FreeBSD (Arduino Print class)
Project:  https://github.com/slviajero/MCUFRIEND_kbv
```

Fetched into `arduino/MacroDeckR4/.libraries/` by `build.sh`; the stock library
has no RA4M1 support. Its `license.txt` carries both texts and ships with the
firmware source. The fork adds RA4M1 support to David Prentice's MCUFRIEND_kbv,
which inherits from Adafruit_GFX and the Arduino `Print` class.

## Adafruit GFX Library

```
Version:  2.0.1
Licence:  BSD-2-Clause
Copyright (c) 2012 Adafruit Industries.  All rights reserved.
Project:  https://github.com/adafruit/Adafruit-GFX-Library
```

## Adafruit TouchScreen

```
Version:  1.1.6
Licence:  BSD-2-Clause
Copyright (c) 2019 Limor Fried for Adafruit Industries
Project:  https://github.com/adafruit/Adafruit_TouchScreen
```

Both Adafruit libraries use this text:

> Software License Agreement (BSD License)
>
> Redistribution and use in source and binary forms, with or without
> modification, are permitted provided that the following conditions are met:
>
> - Redistributions of source code must retain the above copyright notice, this
>   list of conditions and the following disclaimer.
> - Redistributions in binary form must reproduce the above copyright notice,
>   this list of conditions and the following disclaimer in the documentation
>   and/or other materials provided with the distribution.
>
> THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
> AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
> IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
> ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
> LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
> CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
> SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
> INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
> CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
> ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
> POSSIBILITY OF SUCH DAMAGE.

---

## Not covered here

**HIDMaestro** is named in the README as the Windows virtual-gamepad option but
is not vendored, linked or shipped by this project, and its licence has not been
reviewed. Check it before depending on it in a Windows build.

**Discord** is referenced only as an example consumer of the HID gamepad. No
Discord code or assets are included.
