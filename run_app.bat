@echo off
setlocal
set "PYTHONPATH=%~dp0src"
if exist "%~dp0.venv\Scripts\python.exe" (
    set "COFFE_PYTHON=%~dp0.venv\Scripts\python.exe"
) else (
    set "COFFE_PYTHON=python"
)
"%COFFE_PYTHON%" -m coffe_expo_apk_builder.main
if errorlevel 1 (
    echo.
    echo Coffe Expo Apk Builder encerrou com erro. Consulte os logs em AppData Local.
    pause
)
endlocal
