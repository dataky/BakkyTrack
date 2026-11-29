@echo off
cd /d "%~dp0"

echo ===================================
echo  Build BakkyTrack (onedir) - version defined in version.py
echo ===================================
echo.

REM --- Pre-build checks ---
if not exist "main.py" (
  echo [ERROR] main.py is missing. Run this script from the project root.
  pause
  exit /b 1
)
if not exist "logo.ico" (
  echo [ERROR] logo.ico is missing.
  pause
  exit /b 1
)
if not exist "logo.png" (
  echo [ERROR] logo.png is missing.
  pause
  exit /b 1
)
for %%D in ("all rank" Playlist themes overlays gamepad rlapi-py-main) do (
  if not exist "%%~D" (
    echo [ERROR] Directory missing: %%~D
    pause
    exit /b 1
  )
)

python tools\translations.py compile
if errorlevel 1 exit /b 1

python -m PyInstaller BakkyTrack.spec --clean --noconfirm

IF %ERRORLEVEL% NEQ 0 (
  echo.
  echo [ERROR] Build failed.
  pause
  exit /b 1
)

echo.
echo Copying resources into dist\BakkyTrack\ ...
for %%D in ("all rank" Playlist themes overlays gamepad) do (
  xcopy /E /I /Y "%%~D" "dist\BakkyTrack\%%~D\" >nul
)
copy /Y logo.ico "dist\BakkyTrack\" >nul
copy /Y logo.png "dist\BakkyTrack\" >nul

if not exist "dist\BakkyTrack\BakkyTrack.exe" (
  echo [ERROR] dist\BakkyTrack\BakkyTrack.exe was not created.
  pause
  exit /b 1
)

echo.
echo [OK] Build finished: dist\BakkyTrack\BakkyTrack.exe

REM Refresh the icon cache while Explorer stays open.
ie4uinit.exe -ClearIconCache

pause
