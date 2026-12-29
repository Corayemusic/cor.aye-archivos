@echo off
title cor.aye - Recuperador de pendrives
set "BATFILE=%~f0"
if not exist "%~dp0recuperar.py" goto falta
net session >nul 2>&1
if not errorlevel 1 goto admin
echo Pidiendo permisos de administrador...
powershell -NoProfile -Command "Start-Process -FilePath $env:BATFILE -Verb RunAs"
exit /b

:admin
cd /d "%~dp0"
py -3 --version >nul 2>&1
if not errorlevel 1 goto conpy
python --version >nul 2>&1
if not errorlevel 1 goto conpython
echo Falta instalar Python: https://www.python.org/downloads/
echo Al instalarlo, marca la opcion "Add Python to PATH".
goto fin

:conpy
py -3 recuperar.py
goto fin

:conpython
python recuperar.py
goto fin

:falta
echo No encuentro recuperar.py en esta carpeta.
echo Si abriste el ZIP, cerra esta ventana y elegi "Extraer todo" primero.

:fin
echo.
pause
