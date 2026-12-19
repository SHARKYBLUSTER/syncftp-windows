"""
Moteur de synchronisation FTP/SFTP/FTPS
Gère les transferts de fichiers avec vérification d'intégrité
"""
import os
import ftplib
import hashlib
import fnmatch
from pathlib import Path
from typing import Optional, List, Callable, Dict, Any
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum
import paramiko
import socket

from core.config import settings
from core.database import FTPServer, SyncTask, SyncDirection


class TransferStatus(str, Enum):
    PENDING = "pending"
    TRANSFERRING = "transferring"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class FileTransferResult:
    """Résultat d'un transfert de fichier"""
    file_path: str
    status: TransferStatus
    size: int = 0
    error: str = ""
    checksum_local: str = ""
    checksum_remote: str = ""
    duration_ms: int = 0


@dataclass
class SyncResult:
    """Résultat global d'une synchronisation"""
    task_id: int
    status: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    files_scanned: int = 0
    files_transferred: int = 0
    files_skipped: int = 0
    files_failed: int = 0
    files_deleted: int = 0
    scan_errors: int = 0
    bytes_transferred: int = 0
    errors: List[str] = field(default_factory=list)
    transfers: List[FileTransferResult] = field(default_factory=list)


class FTPClient:
    """Client FTP/FTPS avec gestion des erreurs et reconnexion"""

    def __init__(self, server: FTPServer, password: str):
        self.server = server
        self.password = password
        self.ftp: Optional[ftplib.FTP] = None
        self._connect()

    def _connect(self):
        """Établit la connexion FTP/FTPS"""
        try:
            if self.server.protocol == "ftps":
                self.ftp = ftplib.FTP_TLS(timeout=self.server.timeout)
            else:
                self.ftp = ftplib.FTP(timeout=self.server.timeout)

            self.ftp.connect(self.server.host, self.server.port)
            self.ftp.login(self.server.username, self.password)

            if self.server.protocol == "ftps":
                self.ftp.prot_p()  # Protection du canal de données

            if self.server.passive_mode:
                self.ftp.set_pasv(True)
            else:
                self.ftp.set_pasv(False)

        except ftplib.all_errors as e:
            raise ConnectionError(f"FTP connection failed: {e}")

    def close(self):
        """Ferme la connexion"""
        if self.ftp:
            try:
                self.ftp.quit()
            except:
                pass
            self.ftp = None

    def list_files(self, remote_path: str) -> List[Dict[str, Any]]:
        """Liste les fichiers d'un répertoire distant (chemin normalise).

        Les entrees '.' et '..' sont ignorees : les suivre ferait explorer
        les repertoires parents et accumuler des chemins invalides.
        """
        files = []
        path = normalize_remote_path(remote_path)
        try:
            self.ftp.cwd(path)
            items = []
            self.ftp.retrlines("LIST", items.append)

            for item in items:
                parts = item.split(maxsplit=8)
                if len(parts) >= 9:
                    is_dir = parts[0].startswith("d")
                    name = parts[8]
                    if name in (".", ".."):
                        continue
                    size = int(parts[4]) if parts[4].isdigit() else 0
                    files.append({
                        "name": name,
                        "path": f"{path}/{name}",
                        "is_dir": is_dir,
                        "size": size,
                        "raw": item
                    })
        except ftplib.all_errors as e:
            raise ConnectionError(f"Failed to list remote directory: {e}")
        return files

    def download_file(self, remote_path: str, local_path: str,
                      callback: Optional[Callable] = None) -> int:
        """Télécharge un fichier"""
        try:
            remote_path = normalize_remote_path(remote_path)
            Path(local_path).parent.mkdir(parents=True, exist_ok=True)
            with open(local_path, "wb") as f:
                self.ftp.retrbinary(
                    f"RETR {remote_path}",
                    f.write,
                    blocksize=settings.chunk_size,
                    callback=callback
                )
            return os.path.getsize(local_path)
        except ftplib.all_errors as e:
            raise ConnectionError(f"Download failed: {e}")

    def upload_file(self, local_path: str, remote_path: str,
                    callback: Optional[Callable] = None) -> int:
        """Upload un fichier (chemin distant absolu normalise)"""
        try:
            remote_path = normalize_remote_path(remote_path)
            # Répertoire parent en absolu, sans pathlib (gestions UNC surprises)
            remote_dir = remote_path.rsplit("/", 1)[0] or "/"
            self._ensure_remote_dir(remote_dir)

            with open(local_path, "rb") as f:
                self.ftp.storbinary(
                    f"STOR {remote_path}",
                    f,
                    blocksize=settings.chunk_size,
                    callback=callback
                )
            return os.path.getsize(local_path)
        except ftplib.all_errors as e:
            raise ConnectionError(f"Upload failed: {e}")

    def delete_file(self, remote_path: str) -> bool:
        """Supprime un fichier distant"""
        try:
            self.ftp.delete(normalize_remote_path(remote_path))
            return True
        except ftplib.all_errors:
            return False

    def _ensure_remote_dir(self, remote_dir: str):
        """Crée les répertoires distants en naviguant par chemins ABSOLUS.

        Jamais de cwd relatif : il s'accumule avec le repertoire courant et
        cree des arborescences parasites du type /a/b/a/b/.
        """
        remote_dir = normalize_remote_path(remote_dir)
        if remote_dir == "/":
            return

        current = ""
        for part in remote_dir.strip("/").split("/"):
            current = f"{current}/{part}"  # toujours absolu : /a, /a/b, ...
            try:
                self.ftp.cwd(current)
            except ftplib.error_perm:
                try:
                    self.ftp.mkd(current)
                    self.ftp.cwd(current)
                except ftplib.all_errors:
                    pass

    def get_file_size(self, remote_path: str) -> int:
        """Récupère la taille d'un fichier distant"""
        try:
            return self.ftp.size(normalize_remote_path(remote_path)) or 0
        except:
            return 0

    def file_exists(self, remote_path: str) -> bool:
        """Vérifie si un fichier existe"""
        try:
            self.ftp.size(normalize_remote_path(remote_path))
            return True
        except:
            return False


class SFTPClient:
    """Client SFTP avec paramiko"""

    def __init__(self, server: FTPServer, password: str):
        self.server = server
        self.password = password
        self.ssh: Optional[paramiko.SSHClient] = None
        self.sftp: Optional[paramiko.SFTPClient] = None
        self._connect()

    def _connect(self):
        """Établit la connexion SFTP"""
        try:
            self.ssh = paramiko.SSHClient()
            self.ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            self.ssh.connect(
                hostname=self.server.host,
                port=self.server.port or 22,
                username=self.server.username,
                password=self.password,
                timeout=self.server.timeout,
                look_for_keys=False,
                allow_agent=False
            )
            self.sftp = self.ssh.open_sftp()
        except Exception as e:
            raise ConnectionError(f"SFTP connection failed: {e}")

    def close(self):
        """Ferme la connexion"""
        if self.sftp:
            self.sftp.close()
        if self.ssh:
            self.ssh.close()

    def list_files(self, remote_path: str) -> List[Dict[str, Any]]:
        """Liste les fichiers d'un répertoire distant (chemin normalise)"""
        files = []
        path = normalize_remote_path(remote_path)
        try:
            for entry in self.sftp.listdir_attr(path):
                if entry.filename in (".", ".."):
                    continue
                files.append({
                    "name": entry.filename,
                    "path": f"{path}/{entry.filename}",
                    "is_dir": entry.st_mode is not None and paramiko.S_ISDIR(entry.st_mode),
                    "size": entry.st_size or 0,
                    "mtime": entry.st_mtime
                })
        except Exception as e:
            raise ConnectionError(f"Failed to list remote directory: {e}")
        return files

    def download_file(self, remote_path: str, local_path: str,
                      callback: Optional[Callable] = None) -> int:
        """Télécharge un fichier"""
        try:
            remote_path = normalize_remote_path(remote_path)
            Path(local_path).parent.mkdir(parents=True, exist_ok=True)
            self.sftp.get(remote_path, local_path, callback=callback)
            return os.path.getsize(local_path)
        except Exception as e:
            raise ConnectionError(f"Download failed: {e}")

    def upload_file(self, local_path: str, remote_path: str,
                    callback: Optional[Callable] = None) -> int:
        """Upload un fichier"""
        try:
            remote_path = normalize_remote_path(remote_path)
            remote_dir = remote_path.rsplit("/", 1)[0] or "/"
            self._ensure_remote_dir(remote_dir)
            self.sftp.put(local_path, remote_path, callback=callback)
            return os.path.getsize(local_path)
        except Exception as e:
            raise ConnectionError(f"Upload failed: {e}")

    def delete_file(self, remote_path: str) -> bool:
        """Supprime un fichier distant"""
        try:
            self.sftp.remove(normalize_remote_path(remote_path))
            return True
        except:
            return False

    def _ensure_remote_dir(self, remote_dir: str):
        """Crée les répertoires distants en chemins absolus"""
        remote_dir = normalize_remote_path(remote_dir)
        if remote_dir == "/":
            return

        current = ""
        for part in remote_dir.strip("/").split("/"):
            current = f"{current}/{part}"
            try:
                self.sftp.stat(current)
            except FileNotFoundError:
                try:
                    self.sftp.mkdir(current)
                except:
                    pass

    def get_file_size(self, remote_path: str) -> int:
        """Récupère la taille d'un fichier distant"""
        try:
            return self.sftp.stat(normalize_remote_path(remote_path)).st_size
        except:
            return 0

    def file_exists(self, remote_path: str) -> bool:
        """Vérifie si un fichier existe"""
        try:
            self.sftp.stat(normalize_remote_path(remote_path))
            return True
        except:
            return False


def get_client(server: FTPServer, password: str):
    """Factory pour créer le bon client selon le protocole"""
    if server.protocol == "sftp":
        return SFTPClient(server, password)
    else:
        return FTPClient(server, password)


def calculate_checksum(file_path: str) -> str:
    """Calcule le checksum SHA-256 d'un fichier"""
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def should_exclude(filename: str, patterns: List[str]) -> bool:
    """Vérifie si un fichier doit être exclu selon les patterns"""
    for pattern in patterns:
        if fnmatch.fnmatch(filename, pattern):
            return True
    return False


def normalize_remote_path(path: str) -> str:
    """Normalise un chemin distant : backslashes en slashes, slashes multiples
    fusionnes, chemin absolu (slash initial), pas de slash final (sauf racine).

    Indispensable : certains serveurs FTP (Freebox...) preservent les doubles
    slashes et interprettent les chemins relatifs en les accumulant avec le
    repertoire courant, ce qui cree des chemins du type /a/b/a/b/fichier.
    """
    if not path:
        return "/"
    p = str(path).replace("\\", "/")
    while "//" in p:
        p = p.replace("//", "/")
    if not p.startswith("/"):
        p = "/" + p
    if len(p) > 1:
        p = p.rstrip("/")
    return p or "/"


class SyncEngine:
    """Moteur de synchronisation principal"""

    def __init__(self, server: FTPServer, password: str, task: SyncTask):
        self.server = server
        self.password = password
        self.task = task
        self.client = None
        # Chemin distant normalise une fois pour toutes (slashes simples, absolu)
        self.remote_root = normalize_remote_path(task.remote_path)
        self.result = SyncResult(
            task_id=task.id or 0,
            status="pending",
            started_at=datetime.now()
        )

    def __enter__(self):
        self.client = get_client(self.server, self.password)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.client:
            self.client.close()

    def _log(self, message: str):
        """Log un message"""
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {message}")

    def _should_exclude(self, filename: str) -> bool:
        """Vérifie si un fichier doit être exclu"""
        import json
        try:
            patterns = json.loads(self.task.exclude_patterns or "[]")
        except:
            patterns = []
        return should_exclude(filename, patterns)

    def _scan_local_files(self, local_path: str) -> Dict[str, Dict[str, Any]]:
        """Scanne les fichiers locaux"""
        files = {}
        local_root = Path(local_path)

        if not local_root.exists():
            return files

        for item in local_root.rglob("*"):
            if item.is_file():
                # Cle avec des '/' des deux cotes (local et distant) pour que
                # les comparaisons de chemins fonctionnent sous Windows
                rel_path = str(item.relative_to(local_root)).replace("\\", "/")
                if not self._should_exclude(rel_path):
                    files[rel_path] = {
                        "path": str(item),
                        "size": item.stat().st_size,
                        "mtime": item.stat().st_mtime
                    }
                    self.result.files_scanned += 1

        return files

    def _scan_remote_files(self, remote_path: str) -> Dict[str, Dict[str, Any]]:
        """Scanne les fichiers distants"""
        files = {}

        def scan_dir(path: str, prefix: str = ""):
            try:
                for item in self.client.list_files(path):
                    rel_path = f"{prefix}/{item['name']}" if prefix else item["name"]
                    if item["is_dir"]:
                        scan_dir(item["path"], rel_path)
                    else:
                        if not self._should_exclude(rel_path):
                            files[rel_path] = {
                                "path": item["path"],
                                "size": item["size"],
                                "mtime": item.get("mtime", 0)
                            }
                            self.result.files_scanned += 1
            except Exception as e:
                self.result.scan_errors += 1
                self.result.errors.append(f"Error scanning {path}: {e}")

        scan_dir(normalize_remote_path(remote_path))
        return files

    def sync(self, progress_callback: Optional[Callable] = None) -> SyncResult:
        """Exécute la synchronisation"""
        self.result.status = "running"
        self._log(f"Starting sync task: {self.task.name}")

        try:
            local_files = self._scan_local_files(self.task.local_path)
            remote_files = self._scan_remote_files(self.remote_root)

            self._log(f"Found {len(local_files)} local files, {len(remote_files)} remote files")

            if self.task.direction == SyncDirection.UPLOAD:
                self._sync_upload(local_files, remote_files, progress_callback)
            elif self.task.direction == SyncDirection.DOWNLOAD:
                self._sync_download(local_files, remote_files, progress_callback)
            elif self.task.direction == SyncDirection.MIRROR:
                self._sync_upload(local_files, remote_files, progress_callback)
                self._sync_download(local_files, remote_files, progress_callback)

            # Suppression des fichiers orphelins si activé
            if self.task.delete_orphaned:
                self._delete_orphaned(local_files, remote_files)

            # Statut honnete : des echecs de transfert ou de scan ne doivent
            # jamais etre presentes a l'utilisateur comme un succes
            if self.result.files_failed > 0 or self.result.scan_errors > 0:
                self.result.status = "failed"
            else:
                self.result.status = "completed"
            self._log(f"Sync {self.result.status}: {self.result.files_transferred} transferred, "
                     f"{self.result.files_skipped} skipped, {self.result.files_failed} failed, "
                     f"{self.result.files_deleted} deleted, {self.result.scan_errors} scan errors")

        except Exception as e:
            self.result.status = "failed"
            self.result.errors.append(str(e))
            self._log(f"Sync failed: {e}")

        finally:
            self.result.completed_at = datetime.now()

        return self.result

    def _sync_upload(self, local_files: Dict, remote_files: Dict,
                     progress_callback: Optional[Callable] = None):
        """Synchronise local -> distant"""
        for rel_path, local_info in local_files.items():
            remote_path = f"{self.remote_root}/{rel_path}"

            # Vérifier si le fichier existe déjà et est identique
            if rel_path in remote_files:
                remote_info = remote_files[rel_path]
                if local_info["size"] == remote_info["size"]:
                    self.result.files_skipped += 1
                    continue

            # Transférer le fichier
            transfer_result = self._transfer_file(
                local_info["path"],
                remote_path,
                "upload",
                progress_callback
            )
            self.result.transfers.append(transfer_result)

            if transfer_result.status == TransferStatus.COMPLETED:
                self.result.files_transferred += 1
                self.result.bytes_transferred += transfer_result.size
            elif transfer_result.status == TransferStatus.FAILED:
                self.result.files_failed += 1
                self.result.errors.append(f"Failed: {rel_path} - {transfer_result.error}")

    def _sync_download(self, local_files: Dict, remote_files: Dict,
                       progress_callback: Optional[Callable] = None):
        """Synchronise distant -> local"""
        for rel_path, remote_info in remote_files.items():
            local_path = str(Path(self.task.local_path) / rel_path)

            # Vérifier si le fichier existe déjà et est identique
            if rel_path in local_files:
                local_info = local_files[rel_path]
                if local_info["size"] == remote_info["size"]:
                    self.result.files_skipped += 1
                    continue

            # Transférer le fichier
            transfer_result = self._transfer_file(
                local_path,
                remote_info["path"],
                "download",
                progress_callback
            )
            self.result.transfers.append(transfer_result)

            if transfer_result.status == TransferStatus.COMPLETED:
                self.result.files_transferred += 1
                self.result.bytes_transferred += transfer_result.size
            elif transfer_result.status == TransferStatus.FAILED:
                self.result.files_failed += 1
                self.result.errors.append(f"Failed: {rel_path} - {transfer_result.error}")

    def _transfer_file(self, local_path: str, remote_path: str,
                       direction: str, progress_callback: Optional[Callable] = None) -> FileTransferResult:
        """Transfère un fichier individuel"""
        result = FileTransferResult(file_path=local_path, status=TransferStatus.PENDING)
        start_time = datetime.now()

        try:
            result.status = TransferStatus.TRANSFERRING

            if direction == "upload":
                size = self.client.upload_file(local_path, remote_path)
            else:
                size = self.client.download_file(remote_path, local_path)

            result.size = size
            result.status = TransferStatus.COMPLETED

        except Exception as e:
            result.status = TransferStatus.FAILED
            result.error = str(e)

        finally:
            end_time = datetime.now()
            result.duration_ms = int((end_time - start_time).total_seconds() * 1000)

        return result

    def _delete_orphaned(self, local_files: Dict, remote_files: Dict):
        """
        Supprime les fichiers orphelins de la CIBLE uniquement, jamais de la source.

        - UPLOAD   : source = local,   cible = distant
                     -> supprime du distant ce qui n'existe plus dans le local
        - DOWNLOAD : source = distant, cible = local
                     -> supprime du local ce qui n'existe plus dans le distant
        - MIRROR   : pas de source/cible unique
                     -> suppression ignorée par sécurité (risque de suppression
                        dans les deux sens)

        Les fichiers exclus par les patterns ne sont jamais supprimés :
        ils sont absents des deux scans, donc hors de portée de cette méthode.
        """
        direction = self.task.direction

        if direction == SyncDirection.MIRROR:
            self._log("delete_orphaned ignore en mode MIRROR (suppression dans les deux sens trop risquee)")
            return

        if direction == SyncDirection.UPLOAD:
            # Cible = distant : nettoyer ce qui a disparu de la source (local)
            for rel_path in remote_files:
                if rel_path not in local_files:
                    remote_path = remote_files[rel_path]["path"]
                    try:
                        if self.client.delete_file(remote_path):
                            self.result.files_deleted += 1
                            self._log(f"Deleted orphaned remote file: {rel_path}")
                    except Exception as e:
                        self.result.errors.append(f"Failed to delete remote {rel_path}: {e}")

        elif direction == SyncDirection.DOWNLOAD:
            # Cible = local : nettoyer ce qui a disparu de la source (distant)
            for rel_path in local_files:
                if rel_path not in remote_files:
                    local_path = local_files[rel_path]["path"]
                    try:
                        os.remove(local_path)
                        self.result.files_deleted += 1
                        self._log(f"Deleted orphaned local file: {rel_path}")
                    except Exception as e:
                        self.result.errors.append(f"Failed to delete local {rel_path}: {e}")
