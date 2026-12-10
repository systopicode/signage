@echo off
setlocal
set "PATH=%SystemRoot%\System32\OpenSSH;%PATH%"
where ssh.exe >nul 2>nul
if errorlevel 1 goto install_ssh
where scp.exe >nul 2>nul
if errorlevel 1 goto install_ssh
goto find_python

:install_ssh
echo Windows muss den OpenSSH-Client einmalig installieren. Bestaetige die Windows-Abfrage.
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $p=Start-Process powershell.exe -Verb RunAs -Wait -PassThru -ArgumentList '-NoProfile -Command Add-WindowsCapability -Online -Name OpenSSH.Client~~~~0.0.1.0'; exit $p.ExitCode"
if errorlevel 1 exit /b 1
where ssh.exe >nul 2>nul
if errorlevel 1 goto missing_ssh
where scp.exe >nul 2>nul
if errorlevel 1 goto missing_ssh
goto find_python

:missing_ssh
echo OpenSSH ist noch nicht verfuegbar. Pruefe Windows-Einstellungen unter Optionale Features und starte setup.cmd erneut.
exit /b 1

:find_python
py -3 -c "import sys; sys.exit(sys.version_info[0] != 3 or sys.version_info[1] in range(8))" >nul 2>nul
if not errorlevel 1 goto run_launcher
set "FLUXO_PYTHON=%LocalAppData%\Programs\Python\Python313\python.exe"
if exist "%FLUXO_PYTHON%" goto run_python
where winget.exe >nul 2>nul
if errorlevel 1 goto missing_winget

echo Installiere Python mit dem offiziellen Windows Package Manager.
winget install --id Python.Python.3.13 --exact --source winget --scope user
if errorlevel 1 exit /b 1
if exist "%FLUXO_PYTHON%" goto run_python
py -3 -c "import sys; sys.exit(sys.version_info[0] != 3 or sys.version_info[1] in range(8))" >nul 2>nul
if not errorlevel 1 goto run_launcher
echo Python wurde installiert. Oeffne ein neues Terminal und starte setup.cmd erneut.
exit /b 1

:missing_winget
echo WinGet fehlt. Installiere oder aktualisiere Microsoft App Installer und starte setup.cmd erneut.
echo https://apps.microsoft.com/detail/9nblggh4nns1
exit /b 1

:run_launcher
py -3 "%~dp0setup-host.py" setup %*
exit /b %errorlevel%

:run_python
"%FLUXO_PYTHON%" "%~dp0setup-host.py" setup %*
exit /b %errorlevel%
