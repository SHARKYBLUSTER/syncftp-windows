@echo off
chcp 65001 >nul
title SyncFTP - Demarrage avec Windows
color 0B

cd /d "%~dp0"
set "SCRIPT_DIR=%~dp0"
REM Retirer le backslash final pour les manipulations de chemins
set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"
set "STARTUP_DIR=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "SHORTCUT=%STARTUP_DIR%\SyncFTP.lnk"

echo.
echo ============================================================
echo     SyncFTP - Demarrage automatique avec Windows
echo     (raccourci dossier Demarrage, sans droits admin)
echo ============================================================
echo.

REM Vérifier que l'application est installee
if not exist "%SCRIPT_DIR%\venv\Scripts\python.exe" (
    echo [ERREUR] L'application n'est pas installee ^(venv introuvable^).
    echo Executez d'abord "install.bat".
    pause
    exit /b 1
)

REM Avertir si le service Windows est aussi en demarrage automatique
set "SVC_MODE="
sc query SyncFTP >nul 2>&1
if %errorlevel% equ 0 (
    for /f %%a in ('powershell -NoProfile -Command "(Get-Service -Name SyncFTP).StartType" 2^>nul') do set "SVC_MODE=%%a"
)
if /i "%SVC_MODE%"=="Automatic" (
    echo [ATTENTION] Le service Windows SyncFTP est AUSSI en demarrage automatique.
    echo Si les deux demarrent, deux instances tourneront en meme temps ^(double synchronisation^).
    echo Desactivez l'un des deux : "set_startup_mode.bat" pour le service, ou option 1 ci-dessous.
    echo.
)

REM Afficher le menu selon l'existence du raccourci
if exist "%SHORTCUT%" (
    echo Un raccourci SyncFTP existe deja dans le dossier Demarrage.
    echo.
    echo   1. Le supprimer ^(desactiver le demarrage automatique^)
    echo   2. Le recreer
    echo   Q. Annuler
) else (
    echo   1. Installer le demarrage automatique
    echo   Q. Annuler
)
echo.
set /p CHOICE="Votre choix : "

if /i "%CHOICE%"=="Q" exit /b 0

if exist "%SHORTCUT%" (
    if /i "%CHOICE%"=="1" goto :remove
    if /i "%CHOICE%"=="2" goto :install
) else (
    if /i "%CHOICE%"=="1" goto :install
)

echo [ERREUR] Choix invalide.
pause
exit /b 1

:install
echo [INFO] Creation du raccourci dans le dossier Demarrage...
powershell -NoProfile -Command "$ws = New-Object -ComObject WScript.Shell; $lnk = $ws.CreateShortcut('%SHORTCUT%'); $lnk.TargetPath = '%SCRIPT_DIR%\start_syncftp.bat'; $lnk.WorkingDirectory = '%SCRIPT_DIR%'; $lnk.Description = 'SyncFTP - Synchronisation FTP/SFTP'; $lnk.Save()"
if exist "%SHORTCUT%" (
    echo [OK] Demarrage automatique active.
    echo SyncFTP se lancera a chaque ouverture de votre session Windows.
    echo Raccourci : %SHORTCUT%
) else (
    echo [ERREUR] Echec de la creation du raccourci.
)
echo.
pause
exit /b 0

:remove
echo [INFO] Suppression du raccourci...
del /f /q "%SHORTCUT%" >nul 2>&1
if exist "%SHORTCUT%" (
    echo [ERREUR] Impossible de supprimer le raccourci.
) else (
    echo [OK] Demarrage automatique desactive.
)
echo.
pause
