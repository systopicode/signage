@echo off
where wsl.exe >nul 2>nul || (echo Bitte Ubuntu unter WSL 2 installieren. & pause & exit /b 1)
pushd "%~dp0" || exit /b 1
wsl.exe -d Ubuntu --exec /bin/bash ./setup-r1.sh %*
set "result=%errorlevel%"
popd
if not "%result%"=="0" pause
exit /b %result%
