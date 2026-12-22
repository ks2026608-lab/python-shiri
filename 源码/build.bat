@echo off
rem Build from the project directory even when launched by double-click.
cd /d "%~dp0"
py -m pip install matplotlib "pillow>=9.1" pyinstaller || goto failed
rem Bundle artwork only. Each user's database stays beside the EXE in data.
py -m PyInstaller --noconfirm --onefile --windowed --name Manager ^
    --icon "assets\shiri.ico" ^
    --add-data "assets\shiri.png;assets" ^
    --add-data "assets\lake.png;assets" ^
    --exclude-module torch --exclude-module torchvision --exclude-module tensorflow ^
    --exclude-module scipy --exclude-module pandas --exclude-module cv2 ^
    --exclude-module IPython --exclude-module pytest --exclude-module sklearn ^
    --exclude-module PyQt5 --exclude-module PyQt6 --exclude-module PySide6 ^
    --hidden-import matplotlib.backends.backend_tkagg main.py || goto failed
echo Done. Run dist\Manager.exe
pause
exit /b 0
:failed
echo Build failed. Check Python and the messages above.
pause
exit /b 1
