"""
Gestion de la base de données SQLite
Stockage des serveurs FTP, tâches de sync, historique
"""
import sqlite3
import json
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any
from contextlib import contextmanager
from dataclasses import dataclass, asdict
from enum import Enum

from core.config import settings


class ServerProtocol(str, Enum):
    FTP = "ftp"
    FTPS = "ftps"
    SFTP = "sftp"


class SyncDirection(str, Enum):
    UPLOAD = "upload"
    DOWNLOAD = "download"
    MIRROR = "mirror"


class SyncStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class FTPServer:
    """Serveur FTP/SFTP configuré"""
    id: Optional[int] = None
    name: str = ""
    host: str = ""
    port: int = 21
    protocol: str = "ftp"
    username: str = ""
    encrypted_password: str = ""
    passive_mode: bool = True
    timeout: int = 300
    is_active: bool = True
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


@dataclass
class SyncTask:
    """Tâche de synchronisation"""
    id: Optional[int] = None
    name: str = ""
    server_id: int = 0
    local_path: str = ""
    remote_path: str = ""
    direction: str = "upload"
    delete_orphaned: bool = False
    exclude_patterns: str = "[]"  # JSON array
    is_scheduled: bool = False
    cron_expression: str = ""
    is_active: bool = True
    last_run: Optional[str] = None
    last_status: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


@dataclass
class SyncLog:
    """Log d'exécution d'une synchronisation"""
    id: Optional[int] = None
    task_id: int = 0
    status: str = "pending"
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    files_transferred: int = 0
    files_skipped: int = 0
    files_failed: int = 0
    bytes_transferred: int = 0
    error_message: str = ""
    details: str = "{}"  # JSON


class Database:
    """Gestionnaire de base de données SQLite"""

    def __init__(self, db_path: Path = None):
        self.db_path = db_path or settings.db_file
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def get_connection(self):
        """Context manager pour les connexions"""
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self):
        """Initialise le schéma de la base de données"""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            # Table des serveurs FTP
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS ftp_servers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    host TEXT NOT NULL,
                    port INTEGER DEFAULT 21,
                    protocol TEXT DEFAULT 'ftp',
                    username TEXT NOT NULL,
                    encrypted_password TEXT NOT NULL,
                    passive_mode INTEGER DEFAULT 1,
                    timeout INTEGER DEFAULT 300,
                    is_active INTEGER DEFAULT 1,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Table des tâches de synchronisation
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sync_tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    server_id INTEGER NOT NULL,
                    local_path TEXT NOT NULL,
                    remote_path TEXT NOT NULL,
                    direction TEXT DEFAULT 'upload',
                    delete_orphaned INTEGER DEFAULT 0,
                    exclude_patterns TEXT DEFAULT '[]',
                    is_scheduled INTEGER DEFAULT 0,
                    cron_expression TEXT DEFAULT '',
                    is_active INTEGER DEFAULT 1,
                    last_run TEXT,
                    last_status TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (server_id) REFERENCES ftp_servers(id) ON DELETE CASCADE
                )
            """)

            # Table des logs de synchronisation
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sync_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id INTEGER NOT NULL,
                    status TEXT DEFAULT 'pending',
                    started_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    completed_at TEXT,
                    files_transferred INTEGER DEFAULT 0,
                    files_skipped INTEGER DEFAULT 0,
                    files_failed INTEGER DEFAULT 0,
                    bytes_transferred INTEGER DEFAULT 0,
                    error_message TEXT DEFAULT '',
                    details TEXT DEFAULT '{}',
                    FOREIGN KEY (task_id) REFERENCES sync_tasks(id) ON DELETE CASCADE
                )
            """)

            # Index pour améliorer les performances
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_server ON sync_tasks(server_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_task ON sync_logs(task_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_status ON sync_logs(status)")

            conn.commit()

    # ============== FTP Servers ==============

    def add_server(self, server: FTPServer) -> int:
        """Ajoute un serveur FTP"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO ftp_servers
                (name, host, port, protocol, username, encrypted_password,
                 passive_mode, timeout, is_active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                server.name, server.host, server.port, server.protocol,
                server.username, server.encrypted_password,
                int(server.passive_mode), server.timeout, int(server.is_active)
            ))
            return cursor.lastrowid

    def get_server(self, server_id: int) -> Optional[FTPServer]:
        """Récupère un serveur par son ID"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM ftp_servers WHERE id = ?", (server_id,))
            row = cursor.fetchone()
            if row:
                return FTPServer(**dict(row))
            return None

    def get_all_servers(self, active_only: bool = False) -> List[FTPServer]:
        """Récupère tous les serveurs"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            query = "SELECT * FROM ftp_servers"
            if active_only:
                query += " WHERE is_active = 1"
            query += " ORDER BY name"
            cursor.execute(query)
            return [FTPServer(**dict(row)) for row in cursor.fetchall()]

    def update_server(self, server: FTPServer) -> bool:
        """Met à jour un serveur"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE ftp_servers SET
                    name = ?, host = ?, port = ?, protocol = ?,
                    username = ?, encrypted_password = ?, passive_mode = ?,
                    timeout = ?, is_active = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (
                server.name, server.host, server.port, server.protocol,
                server.username, server.encrypted_password,
                int(server.passive_mode), server.timeout,
                int(server.is_active), server.id
            ))
            return cursor.rowcount > 0

    def delete_server(self, server_id: int) -> bool:
        """Supprime un serveur"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM ftp_servers WHERE id = ?", (server_id,))
            return cursor.rowcount > 0

    # ============== Sync Tasks ==============

    def add_task(self, task: SyncTask) -> int:
        """Ajoute une tâche de synchronisation"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO sync_tasks
                (name, server_id, local_path, remote_path, direction,
                 delete_orphaned, exclude_patterns, is_scheduled,
                 cron_expression, is_active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                task.name, task.server_id, task.local_path, task.remote_path,
                task.direction, int(task.delete_orphaned), task.exclude_patterns,
                int(task.is_scheduled), task.cron_expression, int(task.is_active)
            ))
            return cursor.lastrowid

    def get_task(self, task_id: int) -> Optional[SyncTask]:
        """Récupère une tâche par son ID"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM sync_tasks WHERE id = ?", (task_id,))
            row = cursor.fetchone()
            if row:
                return SyncTask(**dict(row))
            return None

    def get_all_tasks(self, active_only: bool = False) -> List[SyncTask]:
        """Récupère toutes les tâches"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            query = "SELECT * FROM sync_tasks"
            if active_only:
                query += " WHERE is_active = 1"
            query += " ORDER BY name"
            cursor.execute(query)
            return [SyncTask(**dict(row)) for row in cursor.fetchall()]

    def get_tasks_by_server(self, server_id: int) -> List[SyncTask]:
        """Récupère les tâches d'un serveur"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM sync_tasks WHERE server_id = ? ORDER BY name",
                (server_id,)
            )
            return [SyncTask(**dict(row)) for row in cursor.fetchall()]

    def update_task(self, task: SyncTask) -> bool:
        """Met à jour une tâche"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE sync_tasks SET
                    name = ?, server_id = ?, local_path = ?, remote_path = ?,
                    direction = ?, delete_orphaned = ?, exclude_patterns = ?,
                    is_scheduled = ?, cron_expression = ?, is_active = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (
                task.name, task.server_id, task.local_path, task.remote_path,
                task.direction, int(task.delete_orphaned), task.exclude_patterns,
                int(task.is_scheduled), task.cron_expression,
                int(task.is_active), task.id
            ))
            return cursor.rowcount > 0

    def update_task_status(self, task_id: int, status: str) -> bool:
        """Met à jour le dernier statut d'une tâche"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE sync_tasks SET
                    last_run = CURRENT_TIMESTAMP,
                    last_status = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (status, task_id))
            return cursor.rowcount > 0

    def delete_task(self, task_id: int) -> bool:
        """Supprime une tâche"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM sync_tasks WHERE id = ?", (task_id,))
            return cursor.rowcount > 0

    # ============== Sync Logs ==============

    def add_log(self, log: SyncLog) -> int:
        """Ajoute un log de synchronisation"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO sync_logs
                (task_id, status, started_at, completed_at, files_transferred,
                 files_skipped, files_failed, bytes_transferred, error_message, details)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                log.task_id, log.status, log.started_at, log.completed_at,
                log.files_transferred, log.files_skipped, log.files_failed,
                log.bytes_transferred, log.error_message, log.details
            ))
            return cursor.lastrowid

    def update_log(self, log: SyncLog) -> bool:
        """Met à jour un log"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE sync_logs SET
                    status = ?, completed_at = ?, files_transferred = ?,
                    files_skipped = ?, files_failed = ?, bytes_transferred = ?,
                    error_message = ?, details = ?
                WHERE id = ?
            """, (
                log.status, log.completed_at, log.files_transferred,
                log.files_skipped, log.files_failed, log.bytes_transferred,
                log.error_message, log.details, log.id
            ))
            return cursor.rowcount > 0

    def get_task_logs(self, task_id: int, limit: int = 50) -> List[SyncLog]:
        """Récupère les logs d'une tâche"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM sync_logs
                WHERE task_id = ?
                ORDER BY started_at DESC
                LIMIT ?
            """, (task_id, limit))
            return [SyncLog(**dict(row)) for row in cursor.fetchall()]

    def get_recent_logs(self, limit: int = 100) -> List[SyncLog]:
        """Récupère les logs récents"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM sync_logs
                ORDER BY started_at DESC
                LIMIT ?
            """, (limit,))
            return [SyncLog(**dict(row)) for row in cursor.fetchall()]

    def cleanup_old_logs(self, days: int = 30) -> int:
        """Supprime les logs plus anciens que X jours"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                DELETE FROM sync_logs
                WHERE started_at < datetime('now', ?)
            """, (f"-{days} days",))
            return cursor.rowcount


# Instance globale de la base de données
db = Database()
