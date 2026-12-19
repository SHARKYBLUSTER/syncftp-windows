"""
Planificateur de tâches de synchronisation
Gère l'exécution périodique des tâches selon leur configuration
"""
import threading
import time
import json
from datetime import datetime, timedelta
from typing import Dict, Optional, Callable
from dataclasses import dataclass
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from core.config import settings
from core.database import db, SyncTask, SyncLog, SyncStatus, FTPServer
from core.sync_engine import SyncEngine, SyncResult
from core.security import decrypt_credential


@dataclass
class TaskExecution:
    """Exécution en cours d'une tâche"""
    task_id: int
    thread: threading.Thread
    started_at: datetime
    status: str = "running"


class SyncScheduler:
    """Planificateur de synchronisation"""

    def __init__(self):
        # misfire_grace_time=3600 : au démarrage, rattrape les synchronisations
        # dont l'horaire est passé pendant la fermeture de l'application (fenêtre d'1 heure)
        # coalesce=True : fusionne les exécutions manquées multiples en une seule
        # max_instances=1 : évite les chevauchements d'une même tâche
        self.scheduler = BackgroundScheduler(
            job_defaults={
                "misfire_grace_time": 3600,
                "coalesce": True,
                "max_instances": 1,
            }
        )
        self.running_tasks: Dict[int, TaskExecution] = {}
        self.lock = threading.Lock()
        self.on_task_complete: Optional[Callable] = None
        self.on_task_progress: Optional[Callable] = None

    def start(self):
        """Démarre le planificateur"""
        self.scheduler.start()
        self._load_scheduled_tasks()

    def stop(self):
        """Arrête le planificateur"""
        self.scheduler.shutdown(wait=False)
        self._stop_all_tasks()

    def _load_scheduled_tasks(self):
        """Charge les tâches planifiées depuis la base de données"""
        tasks = db.get_all_tasks(active_only=True)
        count = 0
        for task in tasks:
            if task.is_scheduled and task.cron_expression:
                self.schedule_task(task)
                count += 1
        print(f"Loaded {count} scheduled task(s)")

    def schedule_task(self, task: SyncTask):
        """Planifie une tâche selon son expression cron"""
        job_id = f"task_{task.id}"

        # Supprimer l'ancien job s'il existe
        if self.scheduler.get_job(job_id):
            self.scheduler.remove_job(job_id)

        if not task.is_active or not task.is_scheduled:
            return

        try:
            # Parser l'expression cron (format: minute hour day month day_of_week)
            parts = task.cron_expression.split()
            if len(parts) == 5:
                trigger = CronTrigger(
                    minute=parts[0],
                    hour=parts[1],
                    day=parts[2],
                    month=parts[3],
                    day_of_week=parts[4]
                )
            else:
                # Format intervalle simple (ex: "*/30" pour toutes les 30 minutes)
                trigger = IntervalTrigger(minutes=30)

            self.scheduler.add_job(
                func=self.execute_task,
                trigger=trigger,
                args=[task.id],
                id=job_id,
                name=task.name,
                replace_existing=True
            )
        except Exception as e:
            print(f"Failed to schedule task {task.id}: {e}")

    def unschedule_task(self, task_id: int):
        """Annule la planification d'une tâche"""
        job_id = f"task_{task_id}"
        if self.scheduler.get_job(job_id):
            self.scheduler.remove_job(job_id)

    def execute_task(self, task_id: int) -> Optional[SyncResult]:
        """Exécute une tâche de synchronisation"""
        with self.lock:
            if task_id in self.running_tasks:
                print(f"Task {task_id} is already running")
                return None

        task = db.get_task(task_id)
        if not task or not task.is_active:
            return None

        server = db.get_server(task.server_id)
        if not server or not server.is_active:
            return None

        # Créer le log d'exécution
        log = SyncLog(
            task_id=task_id,
            status=SyncStatus.RUNNING,
            started_at=datetime.now().isoformat()
        )
        log_id = db.add_log(log)

        # Marquer comme en cours
        execution = TaskExecution(
            task_id=task_id,
            thread=threading.current_thread(),
            started_at=datetime.now()
        )
        with self.lock:
            self.running_tasks[task_id] = execution

        try:
            # Déchiffrer le mot de passe
            password = decrypt_credential(server.encrypted_password)

            # Exécuter la synchronisation
            with SyncEngine(server, password, task) as engine:
                result = engine.sync(progress_callback=lambda p: self._on_progress(task_id, p))

            # Mettre à jour le log
            log.id = log_id
            log.status = result.status
            log.completed_at = result.completed_at.isoformat() if result.completed_at else None
            log.files_transferred = result.files_transferred
            log.files_skipped = result.files_skipped
            log.files_failed = result.files_failed
            log.bytes_transferred = result.bytes_transferred
            log.error_message = "; ".join(result.errors) if result.errors else ""
            log.details = json.dumps({
                "files_scanned": result.files_scanned,
                "transfers": [
                    {
                        "file": t.file_path,
                        "status": t.status,
                        "size": t.size,
                        "error": t.error
                    }
                    for t in result.transfers
                ]
            })
            db.update_log(log)

            # Mettre à jour le statut de la tâche
            db.update_task_status(task_id, result.status)

            # Callback de completion
            if self.on_task_complete:
                self.on_task_complete(task_id, result)

            return result

        except Exception as e:
            # Gérer les erreurs
            log.id = log_id
            log.status = SyncStatus.FAILED
            log.completed_at = datetime.now().isoformat()
            log.error_message = str(e)
            db.update_log(log)
            db.update_task_status(task_id, SyncStatus.FAILED)
            print(f"Task {task_id} failed: {e}")
            return None

        finally:
            with self.lock:
                self.running_tasks.pop(task_id, None)

    def execute_task_async(self, task_id: int):
        """Exécute une tâche dans un thread séparé"""
        thread = threading.Thread(target=self.execute_task, args=(task_id,), daemon=True)
        thread.start()

    def _on_progress(self, task_id: int, progress: dict):
        """Callback de progression"""
        if self.on_task_progress:
            self.on_task_progress(task_id, progress)

    def _stop_all_tasks(self):
        """Arrête toutes les tâches en cours"""
        with self.lock:
            for task_id, execution in self.running_tasks.items():
                print(f"Stopping task {task_id}...")
            self.running_tasks.clear()

    def get_running_tasks(self) -> Dict[int, TaskExecution]:
        """Retourne les tâches en cours d'exécution"""
        with self.lock:
            return self.running_tasks.copy()

    def is_task_running(self, task_id: int) -> bool:
        """Vérifie si une tâche est en cours"""
        with self.lock:
            return task_id in self.running_tasks


# Instance globale du planificateur
scheduler = SyncScheduler()
