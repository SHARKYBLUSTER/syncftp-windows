@echo off
chcp 65001 >nul
title SyncFTP
color 0B

cd /d "%~dp0"

REM Vérifier si l'environnement virtuel existe
if not exist "venv\Scripts\python.exe" (
    echo [ERREUR] Environnement virtuel non trouve.
    echo Veuillez d'abord executer "install.bat"
    pause
    exit /b 1
)

REM Activer l'environnement virtuel et lancer l'application
echo Demarrage de SyncFTP...
echo.
echo L'icone apparaitra dans la zone de notification (system tray).
echo L'interface web sera disponible sur: http://127.0.0.1:8765
echo.
echo Pour arrêter: clic droit sur l'icone ^> Quitter

venv\Scripts\python.exe tray_app.py

if errorlevel 1 (
    echo.
    echo [ERREUR] SyncFTP s'est termine avec une erreur.
    pause
)
