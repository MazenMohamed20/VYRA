@echo off
REM Build VYRA.exe on Windows. Needs Python 3.9-3.12 on PATH.
REM The result is dist\VYRA.exe, a single file with the model inside.

python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python -m pytest tests
if errorlevel 1 goto :error

python -m PyInstaller --noconfirm vyra.spec
if errorlevel 1 goto :error

echo.
echo Built dist\VYRA.exe
dist\VYRA.exe --version
goto :eof

:error
echo Build failed.
exit /b 1
