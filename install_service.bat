@echo off
chcp 65001 >nul
title SyncFTP - Installation Service Windows
color 0E

REM Vérifier les droits administrateur
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo [ERREUR] Ce script necessite les droits administrateur.
    echo Clic droit sur ce fichier ^> "Executer en tant qu'administrateur"
    pause
    exit /b 1
)

cd /d "%~dp0"
set "SCRIPT_DIR=%~dp0"
set "SERVICE_NAME=SyncFTP"
set "PYTHON_PATH=%SCRIPT_DIR%venv\Scripts\python.exe"
set "SCRIPT_PATH=%SCRIPT_DIR%tray_app.py"

echo.
echo ============================================================
echo    SyncFTP - Installation du Service Windows
echo ============================================================
echo.

REM Vérifier que Python existe
if not exist "%PYTHON_PATH%" (
    echo [ERREUR] Python virtuel non trouve: %PYTHON_PATH%
    echo Veuillez d'abord executer "install.bat"
    pause
    exit /b 1
)

REM Vérifier si NSSM est disponible, sinon utiliser sc.exe
echo [INFO] Methode d'installation du service...

REM Télécharger NSSM si nécessaire (Non-Sucking Service Manager)
set "NSSM_PATH=%SCRIPT_DIR%nssm.exe"

if not exist "%NSSM_PATH%" (
    echo [INFO] Telechargement de NSSM...
    powershell -Command "Invoke-WebRequest -Uri 'https://nssm.cc/release/nssm-2.24.zip' -OutFile '%SCRIPT_DIR%nssm.zip'"
    powershell -Command "Expand-Archive -Path '%SCRIPT_DIR%nssm.zip' -DestinationPath '%SCRIPT_DIR%nssm' -Force"
    copy "%SCRIPT_DIR%nssm\nssm-2.24\win64\nssm.exe" "%NSSM_PATH%"
    rmdir /s /q "%SCRIPT_DIR%nssm"
    del "%SCRIPT_DIR%nssm.zip"
)

REM Choix du mode de demarrage
echo.
set /p AUTO_START="Demarrer SyncFTP automatiquement avec Windows ? (O/N) : "
set "START_MODE=SERVICE_DEMAND_START"
if /i "%AUTO_START%"=="O" set "START_MODE=SERVICE_AUTO_START"

echo [INFO] Installation du service %SERVICE_NAME% (demarrage: %START_MODE%)...

REM Installer le service avec NSSM
"%NSSM_PATH%" install %SERVICE_NAME% "%PYTHON_PATH%" "%SCRIPT_PATH%"
"%NSSM_PATH%" set %SERVICE_NAME% AppDirectory "%SCRIPT_DIR%"
"%NSSM_PATH%" set %SERVICE_NAME% DisplayName "SyncFTP Synchronization Service"
"%NSSM_PATH%" set %SERVICE_NAME% Description "Service de synchronisation FTP/SFTP avec icone system tray"
"%NSSM_PATH%" set %SERVICE_NAME% Start %START_MODE%
"%NSSM_PATH%" set %SERVICE_NAME% AppStdout "%SCRIPT_DIR%logs\service_stdout.log"
"%NSSM_PATH%" set %SERVICE_NAME% AppStderr "%SCRIPT_DIR%logs\service_stderr.log"
"%NSSM_PATH%" set %SERVICE_NAME% AppRotateFiles 1
"%NSSM_PATH%" set %SERVICE_NAME% AppRotateOnline 1
"%NSSM_PATH%" set %SERVICE_NAME% AppRotateSeconds 86400

echo.
echo [OK] Service installe avec succes !
echo.
echo Commandes utiles:
 echo   Demarrer:  nssm start %SERVICE_NAME%
 echo   Arreter:   nssm stop %SERVICE_NAME%
 echo   Restart:   nssm restart %SERVICE_NAME%
 echo   Status:    nssm status %SERVICE_NAME%
 echo   Supprimer: nssm remove %SERVICE_NAME% confirm
 echo.

REM Demander si on veut démarrer le service
set /p START_NOW="Voulez-vous demarrer le service maintenant? (O/N): "
if /i "%START_NOW%"=="O" (
    "%NSSM_PATH%" start %SERVICE_NAME%
    echo [OK] Service demarre.
)

echo.
pause
