@echo off
setlocal
cd /d "%~dp0"

echo.
echo ==========================================
echo   PosturaIA - Inicio de la aplicacion
echo ==========================================
echo.

set "POSTURAIA_INSTALL=0"

if not exist ".venv\Scripts\python.exe" (
    echo Preparando el entorno local por primera vez...
    py -3.14 -m venv .venv
    if errorlevel 1 (
        python -m venv .venv
    )
    if errorlevel 1 (
        echo No fue posible crear el entorno de Python.
        pause
        exit /b 1
    )
    set "POSTURAIA_INSTALL=1"
)

if not exist ".venv\Scripts\flet.exe" (
    set "POSTURAIA_INSTALL=1"
)

if "%POSTURAIA_INSTALL%"=="1" (
    echo Instalando dependencias del proyecto...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo No fue posible instalar las dependencias.
        pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" main.py
if errorlevel 1 (
    echo.
    echo La aplicacion se cerro con un error.
    pause
)

endlocal
