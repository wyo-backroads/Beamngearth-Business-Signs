@echo off
setlocal
where py >nul 2>nul
if errorlevel 1 (
    python "%~dp0addon.py" install %*
) else (
    py -3 "%~dp0addon.py" install %*
)
set "result=%errorlevel%"
pause
exit /b %result%
