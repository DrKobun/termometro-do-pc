@echo off
cd /d "%~dp0"

:: Solicita privilegio de Administrador automaticamente (necessario para ler o sensor da CPU AMD)
net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "%~dp0app.py"
) else (
    python "%~dp0app.py"
)
