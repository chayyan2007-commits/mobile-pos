@echo off
rem Run this on a Windows 10/11 PC that has Python installed.
cd /d "%~dp0"
python -m venv .venv-win || goto :error
.venv-win\Scripts\python -m pip install -r requirements-dev.txt || goto :error
.venv-win\Scripts\python -m pytest -q || goto :error
.venv-win\Scripts\python -m PyInstaller --noconfirm --clean --onefile --windowed --name POS-System --icon pos/ui/assets/app.ico --add-data pos/ui/assets:pos/ui/assets main.py || goto :error
echo.
echo Done: dist\POS-System.exe
pause
exit /b 0
:error
echo.
echo BUILD FAILED. See the message above.
pause
exit /b 1
