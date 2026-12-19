@echo off
chcp 65001 >nul
title SyncFTP - Desinstallation Service
color 0C

REM Vérifier les droits administrateur
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo [ERREUR] Ce script necessite les droits administrateur.
    pause
    exit /b 1
)

cd /d "%~dp0"
set "SERVICE_NAME=SyncFTP"
set "NSSM_PATH=%~dp0nssm.exe"

echo.
echo ============================================================
echo    SyncFTP - Desinstallation du Service Windows
echo ============================================================
echo.

if not exist "%NSSM_PATH%" (
    echo [ERREUR] NSSM non trouve. Le service est-il installe?
    pause
    exit /b 1
)

echo [INFO] Arret du service...
"%NSSM_PATH%" stop %SERVICE_NAME%
timeout /t 2 >nul

echo [INFO] Suppression du service...
"%NSSM_PATH%" remove %SERVICE_NAME% confirm

echo.
echo [OK] Service supprime avec succes.
echo.
pause
