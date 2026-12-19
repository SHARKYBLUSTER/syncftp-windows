@echo off
chcp 65001 >nul
title SyncFTP - Desinstallation
color 0C

cd /d "%~dp0"
set "SCRIPT_DIR=%~dp0"
REM Retirer le backslash final pour les manipulations de chemins
set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"
set "SHORTCUT=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\SyncFTP.lnk"

echo.
echo ============================================================
echo           SyncFTP - Desinstallation
echo ============================================================
echo.

REM [1/4] Supprimer le raccourci du dossier Demarrage s'il existe
if exist "%SHORTCUT%" (
    echo [1/4] Suppression du raccourci de demarrage automatique...
    del /f /q "%SHORTCUT%" >nul 2>&1
    if exist "%SHORTCUT%" (
        echo [ATTENTION] Impossible de supprimer le raccourci. Supprimez-le via Win+R ^> shell:startup
    ) else (
        echo [OK] Raccourci supprime.
    )
) else (
    echo [1/4] Aucun raccourci de demarrage automatique trouve.
)

REM [2/4] Arreter les processus SyncFTP en cours
echo [2/4] Arret des processus SyncFTP en cours...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*tray_app.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1
timeout /t 1 /nobreak >nul

REM [3/4] Confirmation avant suppression des donnees
echo.
echo [ATTENTION] Cette operation va supprimer DEFINITIVEMENT :
echo   - Le dossier venv ^(environnement Python^)
echo   - La base data\syncftp.db ^(serveurs FTP, mots de passe chiffres, historique^)
echo   - La configuration data\.env ^(cle de chiffrement^) et data\.salt
echo   - Les logs et le dossier d'installation complet
echo.
set /p CONFIRM="Etes-vous sur ? Tapez OUI en majuscules pour confirmer : "
if /i not "%CONFIRM%"=="OUI" (
    echo Annule. Aucune donnee n'a ete supprimee.
    pause
    exit /b 0
)

REM [4/4] Suppression des fichiers puis du dossier (via script differe)
echo [3/4] Suppression des fichiers de l'application...
if exist "%SCRIPT_DIR%\venv" rmdir /s /q "%SCRIPT_DIR%\venv"
if exist "%SCRIPT_DIR%\data" rmdir /s /q "%SCRIPT_DIR%\data"
if exist "%SCRIPT_DIR%\logs" rmdir /s /q "%SCRIPT_DIR%\logs"
if exist "%SCRIPT_DIR%\icons" rmdir /s /q "%SCRIPT_DIR%\icons"
if exist "%SCRIPT_DIR%\__pycache__" rmdir /s /q "%SCRIPT_DIR%\__pycache__"
if exist "%SCRIPT_DIR%\core\__pycache__" rmdir /s /q "%SCRIPT_DIR%\core\__pycache__"
if exist "%SCRIPT_DIR%\web_config\__pycache__" rmdir /s /q "%SCRIPT_DIR%\web_config\__pycache__"

echo [4/4] Suppression du dossier d'installation...
REM Un script .bat ne peut pas supprimer le dossier qui le contient pendant
REM son execution. On genere un script temporaire dans %TEMP% qui :
REM  1. se place dans un repertoire NEUTRE (sinon son propre repertoire
REM     courant, herite de ce script, verrouillerait le dossier a supprimer)
REM  2. attend la fin de ce script
REM  3. supprime le dossier d'installation puis s'auto-supprime
REM Lance via cmd /c (et non /K) pour que le processus se termine vraiment.
set "CLEANUP=%TEMP%\syncftp_cleanup.bat"
> "%CLEANUP%" echo @echo off
>> "%CLEANUP%" echo cd /d "%TEMP%"
>> "%CLEANUP%" echo timeout /t 5 /nobreak ^>nul
>> "%CLEANUP%" echo rmdir /s /q "%SCRIPT_DIR%"
>> "%CLEANUP%" echo if exist "%SCRIPT_DIR%" echo [INFO] Des fichiers subsistent dans "%SCRIPT_DIR%" ^(fichier ouvert ailleurs^). Suppression manuelle requise.
>> "%CLEANUP%" echo del "%%~f0"
start "" /min cmd /c "%CLEANUP%"

echo [OK] Desinstallation terminee. Ce script va se fermer.
echo Si le dossier existe encore dans quelques secondes, c'est qu'un fichier y est ouvert
echo ^(explorateur, terminal^) : supprimez-le alors manuellement.
timeout /t 2 /nobreak >nul
