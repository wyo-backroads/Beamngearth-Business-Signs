@echo off
setlocal
rem Run the removal in Python without a working directory inside the install.
cd /d "%TEMP%"
where py >nul 2>nul
if errorlevel 1 (
    python "%~dp0addon.py" uninstall %*
) else (
    py -3 "%~dp0addon.py" uninstall %*
)
set "result=%errorlevel%"
pause
exit /b %result%
