@echo off
chcp 65001 >nul
title SyncFTP - Desinstallation
color 0C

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
REM Retirer le backslash final pour les manipulations de chemins
set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"
set "SERVICE_NAME=SyncFTP"
set "NSSM_PATH=%SCRIPT_DIR%\nssm.exe"

echo.
echo ============================================================
echo           SyncFTP - Desinstallation
echo ============================================================
echo.
echo   1. Desinstaller uniquement le service Windows
echo      (conserve les fichiers et la configuration pour une reinstallation)
echo   2. Desinstallation complete
echo      (supprime le service, l'application, les donnees et le dossier)
echo   Q. Annuler
echo.
set /p CHOICE="Votre choix (1/2/Q) : "

if /i "%CHOICE%"=="Q" (
    echo Annule.
    timeout /t 1 /nobreak >nul
    exit /b 0
)
if /i "%CHOICE%"=="1" set "MODE=service"
if /i "%CHOICE%"=="2" set "MODE=full"
if not defined MODE (
    echo [ERREUR] Choix invalide.
    pause
    exit /b 1
)

echo.
echo [1/4] Arret des processus SyncFTP en cours...
REM Arrete les instances lancees manuellement (start_syncftp.bat) et le service
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*tray_app.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1

echo [2/4] Suppression du service Windows "%SERVICE_NAME%"...
if exist "%NSSM_PATH%" (
    "%NSSM_PATH%" stop %SERVICE_NAME% >nul 2>&1
    timeout /t 2 /nobreak >nul
    "%NSSM_PATH%" remove %SERVICE_NAME% confirm >nul 2>&1
)
REM Filet de securite : si le service existe encore (NSSM absent ou echec), on passe par sc.exe
sc query %SERVICE_NAME% >nul 2>&1
if %errorlevel% equ 0 (
    sc stop %SERVICE_NAME% >nul 2>&1
    timeout /t 2 /nobreak >nul
    sc delete %SERVICE_NAME% >nul 2>&1
)
sc query %SERVICE_NAME% >nul 2>&1
if %errorlevel% equ 0 (
    echo [ATTENTION] Le service existe encore. Supprimez-le manuellement via services.msc
) else (
    echo [OK] Service supprime.
)

if /i "%MODE%"=="service" (
    echo.
    echo [OK] Desinstallation du service terminee.
    echo Les fichiers de l'application sont conserves dans :
    echo   %SCRIPT_DIR%
    echo Pour tout supprimer plus tard, relancez ce script et choisissez l'option 2.
    echo.
    pause
    exit /b 0
)

REM ===== Mode desinstallation complete =====
echo.
echo [ATTENTION] La desinstallation complete va supprimer DEFINITIVEMENT :
echo   - Le dossier venv ^(environnement Python^)
echo   - La base data\syncftp.db ^(serveurs FTP, mots de passe chiffres, historique^)
echo   - La configuration data\.env ^(cle de chiffrement^) et data\.salt
echo   - Les logs, nssm.exe et le dossier d'installation complet
echo.
set /p CONFIRM="Etes-vous sur ? Tapez OUI en majuscules pour confirmer : "
if /i not "%CONFIRM%"=="OUI" (
    echo Annule. Aucune donnee n'a ete supprimee.
    pause
    exit /b 0
)

echo.
echo [3/4] Suppression des fichiers de l'application...
if exist "%SCRIPT_DIR%\venv" rmdir /s /q "%SCRIPT_DIR%\venv"
if exist "%SCRIPT_DIR%\data" rmdir /s /q "%SCRIPT_DIR%\data"
if exist "%SCRIPT_DIR%\logs" rmdir /s /q "%SCRIPT_DIR%\logs"
if exist "%SCRIPT_DIR%\icons" rmdir /s /q "%SCRIPT_DIR%\icons"
if exist "%NSSM_PATH%" del /f /q "%NSSM_PATH%"
if exist "%SCRIPT_DIR%\nssm.zip" del /f /q "%SCRIPT_DIR%\nssm.zip"
if exist "%SCRIPT_DIR%\nssm" rmdir /s /q "%SCRIPT_DIR%\nssm"
if exist "%SCRIPT_DIR%\__pycache__" rmdir /s /q "%SCRIPT_DIR%\__pycache__"
if exist "%SCRIPT_DIR%\core\__pycache__" rmdir /s /q "%SCRIPT_DIR%\core\__pycache__"

echo [4/4] Suppression du dossier d'installation...
REM Un script .bat ne peut pas supprimer le dossier qui le contient pendant
REM son execution : on genere un script temporaire dans %TEMP% qui attend
REM la fin de ce script, supprime le dossier, puis s'auto-supprime.
set "CLEANUP=%TEMP%\syncftp_cleanup.bat"
> "%CLEANUP%" echo @echo off
>> "%CLEANUP%" echo timeout /t 5 /nobreak ^>nul
>> "%CLEANUP%" echo rmdir /s /q "%SCRIPT_DIR%"
>> "%CLEANUP%" echo if exist "%SCRIPT_DIR%" echo [INFO] Des fichiers subsistent dans "%SCRIPT_DIR%" ^(fichier ouvert ailleurs^). Suppression manuelle requise.
>> "%CLEANUP%" echo del "%%~f0"
start "" /min "%CLEANUP%"

echo [OK] Desinstallation terminee. Ce script va se fermer.
echo Si le dossier existe encore dans quelques secondes, c'est qu'un fichier y est ouvert
echo ^(explorateur, terminal^) : supprimez-le alors manuellement.
timeout /t 2 /nobreak >nul
