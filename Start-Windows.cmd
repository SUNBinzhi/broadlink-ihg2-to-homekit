@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
for %%P in (py python) do (
  %%P -c "import sys, tkinter; assert sys.version_info >= (3,10)" >nul 2>&1 && (
    %%P tools\check.py
    if errorlevel 1 pause
    popd
    exit /b
  )
)
echo Install Python 3.10 or newer with Tcl/Tk from python.org.
pause
popd
