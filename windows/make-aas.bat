@echo off
rem Bot navigation (.aas) for Daikatana maps.
rem   make-aas.bat               every map without one
rem   make-aas.bat e1dm3 mymap   these maps (or drag .bsp files onto this file)
rem   make-aas.bat --force mymap rebuild
setlocal
cd /d "%~dp0"
set "PY="
where py >nul 2>&1 && set "PY=py -3"
if not defined PY for /d %%d in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%d\python.exe" set "PY="%%d\python.exe""
if not defined PY python -c "import sys" >nul 2>&1 && set "PY=python"
if not defined PY (
    echo Python 3 is needed: winget install -e --id Python.Python.3.12
    pause
    exit /b 1
)
%PY% -I "%~dp0aas-tools\make_aas.py" %*
pause
