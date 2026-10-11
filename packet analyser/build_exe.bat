@echo off
setlocal
cd /d "%~dp0"

echo ===============================================
echo P1375 Carousel C/DU ARINC561 Receiver EXE Build
echo ===============================================
echo.

where py >nul 2>nul
if errorlevel 1 (
    echo ERROR: Python launcher "py" was not found.
    exit /b 1
)

echo [1/4] Upgrading pip...
py -m pip install --upgrade pip
if errorlevel 1 goto :fail

echo.
echo [2/4] Installing build/runtime dependencies...
py -m pip install --upgrade pyinstaller pyusb libusb-package numpy
if errorlevel 1 goto :fail

echo.
echo [3/4] Removing old build output...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist P1375_Carousel_CDU_ARINC561_Receiver.spec del /q P1375_Carousel_CDU_ARINC561_Receiver.spec

echo.
echo [4/4] Building Windows EXE...
py -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --windowed ^
  --name "P1375_Carousel_CDU_ARINC561_Receiver" ^
  --icon "app.ico" ^
  --add-data "app.ico;." ^
  --collect-all libusb_package ^
  --hidden-import usb.backend.libusb1 ^
  --hidden-import usb.core ^
  --hidden-import usb.util ^
  "p1375_arinc561_receiver.py"

if errorlevel 1 goto :fail

echo.
echo ===============================================
echo BUILD COMPLETE
echo.
echo EXE:
echo   %CD%\dist\P1375_Carousel_CDU_ARINC561_Receiver.exe
echo ===============================================
echo.
exit /b 0

:fail
echo.
echo ===============================================
echo BUILD FAILED
echo Scroll up for the PyInstaller error.
echo ===============================================
exit /b 1
