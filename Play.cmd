@echo off
setlocal
where py >nul 2>nul
if errorlevel 1 (
    python "%~dp0addon.py" play %*
) else (
    py -3 "%~dp0addon.py" play %*
)
set "result=%errorlevel%"
if not "%result%"=="0" pause
exit /b %result%
