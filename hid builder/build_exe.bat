@echo off
setlocal
cd /d "%~dp0"

echo ===============================================
echo HID Descriptor Builder EXE Build
echo ===============================================
echo.

where py >nul 2>nul
if errorlevel 1 (
    echo ERROR: Python launcher "py" was not found.
    exit /b 1
)

echo [1/3] Installing PyInstaller...
py -m pip install --upgrade pip pyinstaller
if errorlevel 1 goto :fail

echo.
echo [2/3] Removing old build output...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist HID_Descriptor_Builder.spec del /q HID_Descriptor_Builder.spec

echo.
echo [3/3] Building Windows EXE...
py -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --windowed ^
  --name "HID_Descriptor_Builder" ^
  --icon "app.ico" ^
  --add-data "app.ico;." ^
  "hid_builder.py"
if errorlevel 1 goto :fail

echo.
echo BUILD COMPLETE: %CD%\dist\HID_Descriptor_Builder.exe
exit /b 0

:fail
echo.
echo BUILD FAILED. Scroll up for the error.
exit /b 1
