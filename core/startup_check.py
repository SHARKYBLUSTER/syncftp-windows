"""
Contrôles de synchronisation au démarrage de SyncFTP.

Vérifications effectuées dans un thread séparé (sans bloquer l'icône tray) :
1. Accessibilité de la base de données
2. Connexion de chaque serveur FTP/SFTP actif (timeout court)
3. Validité de chaque tâche active (serveur associé, dossier local, cron)

Le résultat est journalisé et transmis à un callback (notification Windows).
Le planificateur rattrape par ailleurs les synchronisations manquées pendant
la fermeture de l'application (misfire_grace_time, voir core/scheduler.py).
"""
import logging
import threading
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from core.database import db, FTPServer
from core.security import decrypt_credential
from core.sync_engine import get_client

logger = logging.getLogger("SyncFTP.StartupCheck")

CONNECTION_TEST_TIMEOUT = 15  # secondes, pour ne pas ralentir le démarrage


def _test_server_connection(server: FTPServer) -> tuple[bool, str]:
    """Teste la connexion à un serveur avec un timeout court."""
    try:
        password = decrypt_credential(server.encrypted_password)
    except Exception as e:
        return False, f"dechiffrement du mot de passe impossible: {e}"

    original_timeout = server.timeout
    server.timeout = min(original_timeout, CONNECTION_TEST_TIMEOUT)
    try:
        client = get_client(server, password)
        client.close()
        return True, "connexion reussie"
    except Exception as e:
        return False, str(e)
    finally:
        server.timeout = original_timeout


def run_startup_checks(on_complete: Optional[Callable[[dict], None]] = None) -> dict:
    """Exécute tous les contrôles de démarrage et retourne un rapport."""
    report = {
        "started_at": datetime.now().isoformat(),
        "database_ok": False,
        "servers": [],
        "tasks": [],
        "errors": [],
        "warnings": [],
    }
    logger.info("=== Controles de demarrage ===")

    # 1. Base de donnees
    try:
        servers = db.get_all_servers()
        tasks = db.get_all_tasks()
        report["database_ok"] = True
        logger.info(f"Base de donnees OK: {len(servers)} serveur(s), {len(tasks)} tache(s)")
    except Exception as e:
        report["errors"].append(f"Base de donnees inaccessible: {e}")
        logger.error(f"Base de donnees inaccessible: {e}")
        if on_complete:
            on_complete(report)
        return report

    # 2. Connexion des serveurs actifs
    for server in servers:
        if not server.is_active:
            continue
        logger.info(f"Test de connexion au serveur '{server.name}' ({server.host})...")
        ok, message = _test_server_connection(server)
        report["servers"].append({
            "id": server.id,
            "name": server.name,
            "ok": ok,
            "message": message,
        })
        if ok:
            logger.info(f"Serveur '{server.name}': {message}")
        else:
            logger.error(f"Serveur '{server.name}' injoignable: {message}")
            report["errors"].append(f"Serveur '{server.name}' injoignable: {message}")

    # 3. Validité des tâches actives
    server_by_id = {s.id: s for s in servers}
    for task in tasks:
        if not task.is_active:
            continue
        task_errors = []
        server = server_by_id.get(task.server_id)
        if server is None:
            task_errors.append(f"serveur #{task.server_id} introuvable")
        elif not server.is_active:
            report["warnings"].append(
                f"Tache '{task.name}': serveur '{server.name}' inactif"
            )
        if not Path(task.local_path).exists():
            task_errors.append(f"dossier local introuvable: {task.local_path}")
        if task.is_scheduled and not task.cron_expression:
            task_errors.append("planification active sans expression cron")

        for e in task_errors:
            report["errors"].append(f"Tache '{task.name}': {e}")
            logger.error(f"Tache '{task.name}': {e}")
        report["tasks"].append({
            "id": task.id,
            "name": task.name,
            "ok": not task_errors,
        })

    logger.info(
        f"Controles termines: {len(report['errors'])} erreur(s), "
        f"{len(report['warnings'])} avertissement(s)"
    )
    if on_complete:
        on_complete(report)
    return report


def run_startup_checks_async(on_complete: Optional[Callable[[dict], None]] = None) -> threading.Thread:
    """Lance les contrôles dans un thread daemon (ne bloque pas le tray)."""
    thread = threading.Thread(
        target=run_startup_checks,
        args=(on_complete,),
        daemon=True,
        name="SyncFTP-StartupChecks",
    )
    thread.start()
    return thread
