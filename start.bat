@echo off
setlocal
cd /d "%~dp0"
title Tapr

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY goto nopython

if not exist ".venv\Scripts\pythonw.exe" (
    echo Tapr wordt voor de eerste keer klaargezet. Dit duurt een minuutje...
    %PY% -m venv .venv
    if errorlevel 1 goto fail
    ".venv\Scripts\python.exe" -m pip install --upgrade pip -q
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt -q
    if errorlevel 1 goto fail
    echo JavaScript-runtime voor YouTube installeren...
    ".venv\Scripts\python.exe" -m pip install deno -q
    set "SC_MODE=create"
) else (
    echo Controleren op nieuwe versies van yt-dlp...
    ".venv\Scripts\python.exe" -m pip install -U -r requirements.txt -q
    set "SC_MODE=update"
)
call :shortcut

start "" ".venv\Scripts\pythonw.exe" app.py
exit /b 0

:shortcut
rem Maakt de bureaubladsnelkoppeling (eerste keer) of werkt het icoon bij (als hij al bestaat).
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$p=[Environment]::GetFolderPath('Desktop')+'\Tapr.lnk';" ^
  "if('%SC_MODE%' -eq 'create' -or (Test-Path $p)){" ^
  "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($p);" ^
  "$s.TargetPath='%~dp0start.bat';$s.WorkingDirectory='%~dp0';$s.WindowStyle=7;" ^
  "if(Test-Path '%~dp0assets\icon.ico'){$s.IconLocation='%~dp0assets\icon.ico,0'};$s.Save()}" >nul 2>nul
exit /b 0

:nopython
echo.
echo Python is niet gevonden op deze PC.
echo Installeer het met dit commando in een terminal:
echo     winget install Python.Python.3.12
echo of download het van python.org en vink "Add python.exe to PATH" aan.
echo Start daarna start.bat opnieuw.
echo.
pause
exit /b 1

:fail
echo.
echo Er ging iets mis bij het installeren. Check je internetverbinding en probeer het opnieuw.
echo Lukt het niet? Verwijder de map .venv en start start.bat opnieuw.
pause
exit /b 1
