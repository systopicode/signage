@echo off
setlocal
set "PATH=%SystemRoot%\System32\OpenSSH;%ProgramFiles%\OpenSSL-Win64\bin;%ProgramFiles%\OpenSSL-Win32\bin;%ProgramFiles%\OpenSSL-WinARM64\bin;%ProgramFiles(x86)%\OpenSSL-Win32\bin;%PATH%"

where ssh.exe >nul 2>nul
if errorlevel 1 (
    echo Windows braucht den OpenSSH-Client. Bitte bestaetige die Windows-Abfrage.
    powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $p=Start-Process powershell.exe -Verb RunAs -Wait -PassThru -ArgumentList '-NoProfile -Command Add-WindowsCapability -Online -Name OpenSSH.Client~~~~0.0.1.0'; exit $p.ExitCode"
    if errorlevel 1 goto failed
)
where ssh.exe >nul 2>nul
if errorlevel 1 goto failed

where openssl.exe >nul 2>nul
if errorlevel 1 (
    echo Installiere OpenSSL Light mit dem Windows Package Manager.
    call :winget ShiningLight.OpenSSL.Light
    if errorlevel 1 goto failed
)
where openssl.exe >nul 2>nul
if errorlevel 1 (
    echo OpenSSL fehlt im Suchpfad. Neuer Start der Einrichtung nach der Installation.
    goto failed
)

py -3 -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul
if not errorlevel 1 goto run_launcher
set "FLUXO_PYTHON=%LocalAppData%\Programs\Python\Python313\python.exe"
if exist "%FLUXO_PYTHON%" goto run_python
echo Installiere Python mit dem Windows Package Manager.
call :winget Python.Python.3.13 --scope user
if errorlevel 1 goto failed
if exist "%FLUXO_PYTHON%" goto run_python
py -3 -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul
if not errorlevel 1 goto run_launcher
echo Python wurde installiert. Bitte die Einrichtung in einem neuen Fenster starten.
goto failed

:run_launcher
py -3 "%~dp0setup-player.py" %*
goto done

:run_python
"%FLUXO_PYTHON%" "%~dp0setup-player.py" %*
goto done

:winget
where winget.exe >nul 2>nul
if errorlevel 1 (
    echo WinGet fehlt. Bitte Microsoft App Installer installieren und erneut starten.
    exit /b 1
)
winget install --id "%~1" --exact --source winget %2 %3
exit /b %errorlevel%

:done
if errorlevel 1 goto failed
exit /b 0

:failed
echo.
echo Die Einrichtung konnte nicht abgeschlossen werden.
pause
exit /b 1
