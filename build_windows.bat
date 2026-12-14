@echo off
chcp 65001 >nul
echo === CODEBOUND.IO: сборка .exe для Windows ===
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller
python tools\build_exe.py
echo.
echo Готово! Игра лежит в папке dist\CODEBOUND.IO  (запускать CODEBOUND.IO.exe)
echo Для itch.io заархивируй папку dist\CODEBOUND.IO в .zip
pause
