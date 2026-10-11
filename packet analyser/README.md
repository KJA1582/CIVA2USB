# P1375 Carousel C/DU ARINC561 Receiver

Tkinter-based ARINC 561 receiver/decoder for the PeakTech P1375 oscilloscope.

## Files

- `p1375_arinc561_receiver.py` — main application
- `build_exe.bat` — Windows PyInstaller build script
- `app.ico` — application icon for Windows
- `app.png` — icon preview/source image

## Run from Python

```bat
py p1375_arinc561_receiver.py
```

Python dependencies:

```bat
py -m pip install pyusb libusb-package numpy
```

## Build Windows EXE

Double-click:

```text
build_exe.bat
```

The executable will be created at:

```text
dist\P1375_Carousel_CDU_ARINC561_Receiver.exe
```

The build script installs/updates:

- PyInstaller
- PyUSB
- libusb-package
- NumPy

## Settings

Per-user settings are stored at:

```text
%APPDATA%\P1375 Carousel CDU\settings.json
```

This includes persistent label colors and other GUI preferences.

## Protocol capture files

Use **File → Export Protocol…** to save a capture as JSON.

Use **File → Import Protocol…** to reopen a saved protocol without connecting the scope.

The capture format stores raw labels/data and timing information so imported captures can be re-decoded by newer versions of the application.

## USB

The Windows machine still needs the same libusb-compatible driver/interface that allows the Python version to communicate with the P1375.

## Application icon

The included icon uses a distinct late-1960s-inspired automotive/electronics badge style.
