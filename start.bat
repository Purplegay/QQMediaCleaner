@echo off
setlocal
cd /d "%~dp0"

powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter 'Name=''python.exe''' | Where-Object { $_.CommandLine -like '*QQMediaCleaner*app.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1

set "PY_EXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if exist "%PY_EXE%" goto :run

set "PY_EXE="
for /f "delims=" %%I in ('where python 2^>nul') do (
    echo %%I | findstr /i "WindowsApps" >nul
    if errorlevel 1 (
        set "PY_EXE=%%I"
        goto :run
    )
)

:run
if "%PY_EXE%"=="" (
    echo [ERROR] Python 3.10+ not found.
    pause
    exit /b 1
)

echo Starting QQMediaCleaner at http://127.0.0.1:18765 ...
"%PY_EXE%" "%~dp0app.py" --port 18765
echo.
echo Server stopped with exit code %ERRORLEVEL%.
pause
