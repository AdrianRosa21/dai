@echo off
setlocal
cd /d "%~dp0"

echo.
echo ==========================================
echo   PosturaIA - Inicio de la aplicacion
echo ==========================================
echo.

set "POSTURAIA_VENV=.venv-modelo"
set "POSTURAIA_INSTALL=0"

if not exist "%POSTURAIA_VENV%\Scripts\python.exe" (
    echo Preparando el entorno compatible con el modelo por primera vez...
    py -3.12 -m venv "%POSTURAIA_VENV%"
    if errorlevel 1 (
        echo Se necesita Python 3.12 para ejecutar MediaPipe y el modelo.
        echo Instale Python 3.12 y vuelva a intentarlo.
        pause
        exit /b 1
    )
    set "POSTURAIA_INSTALL=1"
)

if not exist "%POSTURAIA_VENV%\Scripts\flet.exe" (
    set "POSTURAIA_INSTALL=1"
)

"%POSTURAIA_VENV%\Scripts\python.exe" -c "import cv2, flet, jax, joblib, matplotlib, mediapipe, numpy, sklearn; from importlib.metadata import version; assert version('flet') == '0.86.5'; assert mediapipe.__version__ == '0.10.21'; assert jax.__version__ == '0.7.1'; assert numpy.__version__ == '1.26.4'; assert version('opencv-contrib-python') == '4.11.0.86'; assert sklearn.__version__ == '1.7.2'; assert joblib.__version__ == '1.5.2'" >nul 2>&1
if errorlevel 1 set "POSTURAIA_INSTALL=1"

if "%POSTURAIA_INSTALL%"=="1" (
    echo Instalando dependencias del proyecto...
    "%POSTURAIA_VENV%\Scripts\python.exe" -m pip install --upgrade pip
    "%POSTURAIA_VENV%\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo No fue posible instalar las dependencias.
        pause
        exit /b 1
    )
)

"%POSTURAIA_VENV%\Scripts\python.exe" main.py
if errorlevel 1 (
    echo.
    echo La aplicacion se cerro con un error.
    pause
)

endlocal
