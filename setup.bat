@echo off
cd /d "%~dp0"
py -3.12 -m venv .venv
if errorlevel 1 (
    echo Python 3.12 wurde nicht gefunden. Installiere Python 3.12 oder passe setup.bat an.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if not exist ".env" copy ".env.example" ".env"
echo.
echo Installation abgeschlossen. Trage den API-Key in .env ein und lege credentials.json hier ab.
pause
