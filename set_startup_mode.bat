@echo off
chcp 65001 >nul
title SyncFTP - Mode de demarrage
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
set "SERVICE_NAME=SyncFTP"
set "NSSM_PATH=%~dp0nssm.exe"

echo.
echo ============================================================
echo       SyncFTP - Demarrage avec Windows
echo ============================================================
echo.

REM Vérifier que le service existe
sc query %SERVICE_NAME% >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERREUR] Le service %SERVICE_NAME% n'est pas installe.
    echo Executez d'abord "install_service.bat" en administrateur.
    pause
    exit /b 1
)

REM Afficher le mode actuel (PowerShell : indépendant de la langue de Windows)
for /f %%a in ('powershell -NoProfile -Command "(Get-Service -Name %SERVICE_NAME%).StartType"') do set "CURRENT=%%a"
echo Mode actuel : %CURRENT%
echo.
echo   A. Automatique : SyncFTP demarre avec Windows
echo   M. Manuel       : demarrage uniquement a la demande (nssm start SyncFTP)
echo   Q. Annuler
echo.
set /p CHOICE="Votre choix (A/M/Q) : "

if /i "%CHOICE%"=="Q" (
    echo Annule.
    exit /b 0
)
if /i "%CHOICE%"=="A" set "NEW_MODE=SERVICE_AUTO_START"
if /i "%CHOICE%"=="M" set "NEW_MODE=SERVICE_DEMAND_START"
if not defined NEW_MODE (
    echo [ERREUR] Choix invalide.
    pause
    exit /b 1
)

if exist "%NSSM_PATH%" (
    "%NSSM_PATH%" set %SERVICE_NAME% Start %NEW_MODE% >nul 2>&1
) else (
    REM Fallback sans NSSM
    if /i "%NEW_MODE%"=="SERVICE_AUTO_START" (
        sc config %SERVICE_NAME% start= auto >nul 2>&1
    ) else (
        sc config %SERVICE_NAME% start= demand >nul 2>&1
    )
)

REM Vérification que le changement a bien été appliqué
for /f %%a in ('powershell -NoProfile -Command "(Get-Service -Name %SERVICE_NAME%).StartType"') do set "CHECK=%%a"
echo.
if /i "%NEW_MODE%"=="SERVICE_AUTO_START" (
    if /i "%CHECK%"=="Automatic" (
        echo [OK] SyncFTP demarrera automatiquement avec Windows.
    ) else (
        echo [ATTENTION] Le mode semble etre : %CHECK%. Verifiez dans services.msc
    )
) else (
    if /i "%CHECK%"=="Manual" (
        echo [OK] SyncFTP ne demarrera pas automatiquement. Demarrage manuel : nssm start SyncFTP
    ) else (
        echo [ATTENTION] Le mode semble etre : %CHECK%. Verifiez dans services.msc
    )
)
echo.
pause
