"""
Application System Tray pour SyncFTP
Icône dans la zone de notification Windows avec menu contextuel
"""
import sys
import threading
import logging
from pathlib import Path
from PIL import Image, ImageDraw
import pystray
from pystray import MenuItem as item
import subprocess

from core.config import settings, APP_DIR, ICONS_DIR, LOGS_DIR
from core.database import db
from core.scheduler import scheduler
from core.security import encrypt_credential, decrypt_credential
from core.startup_check import run_startup_checks_async


# Configuration du logging
logging.basicConfig(
    level=getattr(logging, settings.log_level),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(settings.log_file),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("SyncFTP")


def create_icon_image(color: str = "green", size: int = 64) -> Image.Image:
    """Crée une icône simple pour le system tray"""
    image = Image.new("RGB", (size, size), color)
    draw = ImageDraw.Draw(image)

    # Dessiner un symbole de synchronisation (flèches circulaires)
    center = size // 2
    radius = size // 4

    # Couleur de l'icône selon le statut
    if color == "green":
        bg_color = (34, 197, 94)  # Vert - actif
    elif color == "yellow":
        bg_color = (234, 179, 8)  # Jaune - en cours
    elif color == "red":
        bg_color = (239, 68, 68)  # Rouge - erreur
    else:
        bg_color = (107, 114, 128)  # Gris - inactif

    image = Image.new("RGB", (size, size), bg_color)
    draw = ImageDraw.Draw(image)

    # Dessiner deux flèches circulaires (symbole sync)
    white = (255, 255, 255)
    draw.arc([center - radius, center - radius, center + radius, center + radius],
             start=0, end=180, fill=white, width=4)
    draw.arc([center - radius, center - radius, center + radius, center + radius],
             start=180, end=360, fill=white, width=4)

    # Flèches
    draw.polygon([(center + radius - 5, center - 10),
                  (center + radius + 5, center),
                  (center + radius - 5, center + 10)], fill=white)
    draw.polygon([(center - radius + 5, center - 10),
                  (center - radius - 5, center),
                  (center - radius + 5, center + 10)], fill=white)

    return image


class SyncFTPTrayApp:
    """Application system tray principale"""

    def __init__(self):
        self.icon: Optional[pystray.Icon] = None
        self.status = "active"  # active, syncing, error, inactive
        self.scheduler_thread: Optional[threading.Thread] = None
        self._running = True

        # Callbacks du scheduler
        scheduler.on_task_complete = self._on_task_complete
        scheduler.on_task_progress = self._on_task_progress

    def _on_task_complete(self, task_id: int, result):
        """Callback quand une tâche se termine"""
        if result.status == "completed":
            self.set_status("active")
            self._show_notification("SyncFTP", f"Synchronisation terminée: {result.files_transferred} fichier(s) transféré(s)")
        elif result.status == "failed":
            self.set_status("error")
            detail = result.errors[0] if result.errors else "Erreur inconnue"
            self._show_notification(
                "SyncFTP Erreur",
                f"{result.files_failed} fichier(s) en echec, {result.scan_errors} erreur(s) de lecture. {detail[:150]}"
            )

    def _on_task_progress(self, task_id: int, progress: dict):
        """Callback de progression"""
        self.set_status("syncing")

    def _on_startup_checks_complete(self, report: dict):
        """Callback de fin des contrôles de démarrage : notifie et ajuste l'icône"""
        errors = report.get("errors", [])
        warnings = report.get("warnings", [])
        if errors:
            self.set_status("error")
            self._show_notification(
                "SyncFTP - Problèmes détectés",
                f"{len(errors)} erreur(s) au démarrage. Consultez les logs."
            )
        elif warnings:
            self._show_notification(
                "SyncFTP",
                f"Démarrage terminé avec {len(warnings)} avertissement(s)."
            )
        else:
            self.set_status("active")
            self._show_notification(
                "SyncFTP",
                "Démarrage OK : serveurs et tâches vérifiés."
            )

    def on_check_now(self, icon, item):
        """Relance les contrôles de connexion manuellement"""
        self._show_notification("SyncFTP", "Vérification des serveurs en cours...")
        run_startup_checks_async(on_complete=self._on_startup_checks_complete)

    def _show_notification(self, title: str, message: str):
        """Affiche une notification Windows"""
        try:
            from win10toast import ToastNotifier
            toaster = ToastNotifier()
            toaster.show_toast(title, message, duration=5, threaded=True)
        except ImportError:
            # Fallback: notification console
            logger.info(f"{title}: {message}")
        except Exception as e:
            logger.error(f"Notification error: {e}")

    def set_status(self, status: str):
        """Change le statut et met à jour l'icône"""
        self.status = status
        if self.icon:
            color_map = {
                "active": "green",
                "syncing": "yellow",
                "error": "red",
                "inactive": "gray"
            }
            self.icon.icon = create_icon_image(color_map.get(status, "gray"))

    def _start_scheduler(self):
        """Démarre le planificateur dans un thread séparé"""
        def run():
            logger.info("Starting scheduler...")
            scheduler.start()
            logger.info("Scheduler started")

        self.scheduler_thread = threading.Thread(target=run, daemon=True)
        self.scheduler_thread.start()

    def _stop_scheduler(self):
        """Arrête le planificateur"""
        logger.info("Stopping scheduler...")
        scheduler.stop()

    def _start_web_server(self):
        """Démarre l'interface web de configuration dans un thread séparé"""
        if not settings.web_enabled:
            return

        def run():
            try:
                import uvicorn
                from web_config.app import app
                logger.info(f"Starting web interface on http://{settings.web_host}:{settings.web_port}")
                uvicorn.run(app, host=settings.web_host, port=settings.web_port, log_level="warning")
            except Exception as e:
                logger.error(f"Web interface failed to start: {e}")

        self.web_thread = threading.Thread(target=run, daemon=True, name="SyncFTP-Web")
        self.web_thread.start()

    def on_activate(self, icon, item):
        """Action quand on clique sur l'icône"""
        # Ouvrir le dossier de configuration
        config_dir = settings.data_dir
        subprocess.Popen(f'explorer "{config_dir}"', shell=True)

    def on_settings(self, icon, item):
        """Ouvre les paramètres"""
        # Lancer l'interface web de configuration
        if settings.web_enabled:
            import webbrowser
            webbrowser.open(f"http://{settings.web_host}:{settings.web_port}")
        else:
            # Ouvrir le fichier de configuration
            config_file = settings.data_dir / "config.json"
            subprocess.Popen(f'notepad "{config_file}"', shell=True)

    def on_run_now(self, icon, item):
        """Exécute toutes les tâches actives maintenant"""
        def run_all():
            tasks = db.get_all_tasks(active_only=True)
            for task in tasks:
                logger.info(f"Running task: {task.name}")
                scheduler.execute_task_async(task.id)

        threading.Thread(target=run_all, daemon=True).start()
        self._show_notification("SyncFTP", "Synchronisation démarrée...")

    def on_pause_resume(self, icon, item):
        """Met en pause/reprend le planificateur"""
        if scheduler.scheduler.running:
            scheduler.scheduler.pause()
            self.set_status("inactive")
            self._show_notification("SyncFTP", "Synchronisation en pause")
        else:
            scheduler.scheduler.resume()
            self.set_status("active")
            self._show_notification("SyncFTP", "Synchronisation reprise")

    def on_open_logs(self, icon, item):
        """Ouvre le dossier des logs"""
        subprocess.Popen(f'explorer "{LOGS_DIR}"', shell=True)

    def on_quit(self, icon, item):
        """Quitte l'application"""
        logger.info("Shutting down SyncFTP...")
        self._running = False
        self._stop_scheduler()
        icon.stop()

    def run(self):
        """Démarre l'application system tray"""
        logger.info(f"Starting {settings.app_name} v{settings.app_version}")

        # Démarrer le planificateur
        self._start_scheduler()

        # Démarrer l'interface web de configuration (thread séparé)
        self._start_web_server()

        # Contrôles de synchronisation au démarrage (thread séparé, sans bloquer l'icône)
        run_startup_checks_async(on_complete=self._on_startup_checks_complete)

        # Créer le menu
        menu = pystray.Menu(
            item("SyncFTP - Actif", self.on_activate, default=True),
            pystray.Menu.SEPARATOR,
            item("Exécuter maintenant", self.on_run_now),
            item("Contrôler les connexions", self.on_check_now),
            item("Pause/Reprendre", self.on_pause_resume),
            pystray.Menu.SEPARATOR,
            item("Paramètres", self.on_settings),
            item("Ouvrir les logs", self.on_open_logs),
            pystray.Menu.SEPARATOR,
            item("Quitter", self.on_quit),
        )

        # Créer l'icône
        self.icon = pystray.Icon(
            "SyncFTP",
            icon=create_icon_image("green"),
            menu=menu,
            title=f"{settings.app_name} v{settings.app_version}"
        )

        # Exécuter l'icône (bloque jusqu'à la fermeture)
        self.icon.run()

        # Nettoyage à la fermeture
        self._stop_scheduler()
        logger.info("SyncFTP stopped")


def main():
    """Point d'entrée principal"""
    app = SyncFTPTrayApp()
    app.run()


if __name__ == "__main__":
    main()
