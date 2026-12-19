@echo off
chcp 65001 >nul
title SyncFTP - Installation
color 0A

echo.
echo ============================================================
echo           SyncFTP - Installation
echo ============================================================
echo.

REM Vérifier si Python est installé
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERREUR] Python n'est pas installe ou n'est pas dans le PATH.
    echo Veuillez installer Python 3.10+ depuis https://www.python.org/downloads/
    echo.
    pause
    exit /b 1
)

echo [OK] Python detecte:
python --version
echo.

REM Obtenir le répertoire du script
set "SCRIPT_DIR=%~dp0"
cd /d "%SCRIPT_DIR%"

echo [INFO] Repertoire d'installation: %SCRIPT_DIR%
echo.

REM Créer l'environnement virtuel
echo [1/5] Creation de l'environnement virtuel...
if not exist "venv" (
    python -m venv venv
    if errorlevel 1 (
        echo [ERREUR] Impossible de creer l'environnement virtuel.
        pause
        exit /b 1
    )
)
echo [OK] Environnement virtuel pret.
echo.

REM Activer l'environnement virtuel
echo [2/5] Activation de l'environnement virtuel...
call venv\Scripts\activate.bat

REM Mettre à jour pip
echo [3/5] Mise a jour de pip...
python -m pip install --upgrade pip --quiet

REM Installer les dépendances
echo [4/5] Installation des dependances...
pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo [ERREUR] Erreur lors de l'installation des dependances.
    pause
    exit /b 1
)
echo [OK] Dependances installees.
echo.

REM Créer les dossiers nécessaires
echo [5/5] Creation des dossiers...
if not exist "data" mkdir data
if not exist "logs" mkdir logs
if not exist "icons" mkdir icons
echo [OK] Dossiers crees.
echo.

REM Créer le fichier .env s'il n'existe pas
echo [INFO] Configuration initiale...
if not exist "data\.env" (
    echo # SyncFTP Configuration > data\.env
    echo ENCRYPTION_KEY=ChangezCetteCleSecrete32Caracteres! >> data\.env
    echo DEBUG=false >> data\.env
    echo LOG_LEVEL=INFO >> data\.env
    echo WEB_ENABLED=true >> data\.env
    echo WEB_PORT=8765 >> data\.env
    echo [OK] Fichier .env cree. IMPORTANT: Modifiez ENCRYPTION_KEY dans data\.env
) else (
    echo [OK] Fichier .env existe deja.
)

echo.
echo ============================================================
echo               Installation terminee !
echo ============================================================
echo.
echo Pour demarrer SyncFTP:
 echo   1. Double-cliquez sur "start_syncftp.bat"
 echo   2. Ou executez: python tray_app.py
 echo.
echo L'interface web sera disponible sur: http://127.0.0.1:8765
echo.
echo Pour demarrer automatiquement avec Windows (dossier Demarrage):
 echo   Executez "install_startup_shortcut.bat" (sans droits administrateur)
 echo.
pause
