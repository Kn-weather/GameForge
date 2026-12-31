@echo off
cd /d "%~dp0"
py -m pip install -r "%~dp0..\requirements.txt" || goto :fail
py -m PyInstaller --onefile --windowed --name GameForge --add-data "%~dp0..\engine;engine" --add-data "%~dp0..\starter;starter" --workpath "%~dp0GameForge" --distpath "%~dp0..\dist" gameforge.py || goto :fail
copy /y "%~dp0..\dist\GameForge.exe" "%~dp0..\GameForge.exe" >nul || goto :fail
echo Done. Your app is dist\GameForge.exe (the repo-root copy is refreshed too)
pause
exit /b
:fail
echo Build failed. Read the message above.
pause
