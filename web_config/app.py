"""
Interface web de configuration locale pour SyncFTP
FastAPI serveur sur localhost pour gérer serveurs et tâches
"""
import json
from pathlib import Path
from typing import Optional, List
from datetime import datetime
from fastapi import FastAPI, HTTPException, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
import uvicorn

from core.config import settings
from core.database import db, FTPServer, SyncTask, SyncDirection, ServerProtocol
from core.security import encrypt_credential, decrypt_credential
from core.scheduler import scheduler


app = FastAPI(title="SyncFTP Configuration", version=settings.app_version)

# Templates et fichiers statiques
TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"
TEMPLATES_DIR.mkdir(exist_ok=True)
STATIC_DIR.mkdir(exist_ok=True)

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ============== Modèles Pydantic ==============

class ServerCreate(BaseModel):
    name: str
    host: str
    port: int = 21
    protocol: str = "ftp"
    username: str
    password: str
    passive_mode: bool = True
    timeout: int = 300


class ServerUpdate(BaseModel):
    name: Optional[str] = None
    host: Optional[str] = None
    port: Optional[int] = None
    protocol: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    passive_mode: Optional[bool] = None
    timeout: Optional[int] = None
    is_active: Optional[bool] = None


class TaskCreate(BaseModel):
    name: str
    server_id: int
    local_path: str
    remote_path: str
    direction: str = "upload"
    delete_orphaned: bool = False
    exclude_patterns: str = "[]"
    is_scheduled: bool = False
    cron_expression: str = ""


class TaskUpdate(BaseModel):
    name: Optional[str] = None
    server_id: Optional[int] = None
    local_path: Optional[str] = None
    remote_path: Optional[str] = None
    direction: Optional[str] = None
    delete_orphaned: Optional[bool] = None
    exclude_patterns: Optional[str] = None
    is_scheduled: Optional[bool] = None
    cron_expression: Optional[str] = None
    is_active: Optional[bool] = None


# ============== Routes HTML ==============

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Page d'accueil - Dashboard"""
    servers = db.get_all_servers()
    tasks = db.get_all_tasks()
    recent_logs = db.get_recent_logs(limit=10)
    running_tasks = scheduler.get_running_tasks()

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "servers": servers,
        "tasks": tasks,
        "logs": recent_logs,
        "running_tasks": running_tasks,
        "settings": settings
    })


@app.get("/servers", response_class=HTMLResponse)
async def servers_page(request: Request):
    """Page de gestion des serveurs"""
    servers = db.get_all_servers()
    return templates.TemplateResponse("servers.html", {
        "request": request,
        "servers": servers
    })


@app.get("/servers/new", response_class=HTMLResponse)
async def new_server_page(request: Request):
    """Formulaire nouveau serveur"""
    return templates.TemplateResponse("server_form.html", {
        "request": request,
        "server": None,
        "protocols": [p.value for p in ServerProtocol]
    })


@app.get("/servers/{server_id}/edit", response_class=HTMLResponse)
async def edit_server_page(request: Request, server_id: int):
    """Formulaire édition serveur"""
    server = db.get_server(server_id)
    if not server:
        raise HTTPException(status_code=404, detail="Server not found")
    return templates.TemplateResponse("server_form.html", {
        "request": request,
        "server": server,
        "protocols": [p.value for p in ServerProtocol]
    })


@app.get("/tasks", response_class=HTMLResponse)
async def tasks_page(request: Request):
    """Page de gestion des tâches"""
    tasks = db.get_all_tasks()
    servers = db.get_all_servers()
    return templates.TemplateResponse("tasks.html", {
        "request": request,
        "tasks": tasks,
        "servers": servers
    })


@app.get("/tasks/new", response_class=HTMLResponse)
async def new_task_page(request: Request):
    """Formulaire nouvelle tâche"""
    servers = db.get_all_servers(active_only=True)
    return templates.TemplateResponse("task_form.html", {
        "request": request,
        "task": None,
        "servers": servers,
        "directions": [d.value for d in SyncDirection]
    })


@app.get("/tasks/{task_id}/edit", response_class=HTMLResponse)
async def edit_task_page(request: Request, task_id: int):
    """Formulaire édition tâche"""
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    servers = db.get_all_servers(active_only=True)
    return templates.TemplateResponse("task_form.html", {
        "request": request,
        "task": task,
        "servers": servers,
        "directions": [d.value for d in SyncDirection]
    })


@app.get("/logs", response_class=HTMLResponse)
async def logs_page(request: Request):
    """Page des logs"""
    logs = db.get_recent_logs(limit=100)
    return templates.TemplateResponse("logs.html", {
        "request": request,
        "logs": logs
    })


# ============== API Routes - Serveurs ==============

@app.post("/api/servers")
async def create_server(server: ServerCreate):
    """Crée un nouveau serveur FTP"""
    encrypted_pwd = encrypt_credential(server.password)

    ftp_server = FTPServer(
        name=server.name,
        host=server.host,
        port=server.port,
        protocol=server.protocol,
        username=server.username,
        encrypted_password=encrypted_pwd,
        passive_mode=server.passive_mode,
        timeout=server.timeout
    )

    server_id = db.add_server(ftp_server)
    return {"id": server_id, "message": "Server created"}


@app.put("/api/servers/{server_id}")
async def update_server(server_id: int, server: ServerUpdate):
    """Met à jour un serveur"""
    existing = db.get_server(server_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Server not found")

    # Mettre à jour les champs
    if server.name is not None:
        existing.name = server.name
    if server.host is not None:
        existing.host = server.host
    if server.port is not None:
        existing.port = server.port
    if server.protocol is not None:
        existing.protocol = server.protocol
    if server.username is not None:
        existing.username = server.username
    if server.password is not None:
        existing.encrypted_password = encrypt_credential(server.password)
    if server.passive_mode is not None:
        existing.passive_mode = server.passive_mode
    if server.timeout is not None:
        existing.timeout = server.timeout
    if server.is_active is not None:
        existing.is_active = server.is_active

    db.update_server(existing)
    return {"message": "Server updated"}


@app.delete("/api/servers/{server_id}")
async def delete_server(server_id: int):
    """Supprime un serveur"""
    if db.delete_server(server_id):
        return {"message": "Server deleted"}
    raise HTTPException(status_code=404, detail="Server not found")


@app.post("/api/servers/{server_id}/test")
async def test_server(server_id: int):
    """Teste la connexion à un serveur"""
    server = db.get_server(server_id)
    if not server:
        raise HTTPException(status_code=404, detail="Server not found")

    try:
        password = decrypt_credential(server.encrypted_password)
        from core.sync_engine import get_client

        client = get_client(server, password)
        client.close()
        return {"success": True, "message": "Connection successful"}
    except Exception as e:
        return {"success": False, "message": str(e)}


# ============== API Routes - Tâches ==============

@app.post("/api/tasks")
async def create_task(task: TaskCreate):
    """Crée une nouvelle tâche"""
    sync_task = SyncTask(
        name=task.name,
        server_id=task.server_id,
        local_path=task.local_path,
        remote_path=task.remote_path,
        direction=task.direction,
        delete_orphaned=task.delete_orphaned,
        exclude_patterns=task.exclude_patterns,
        is_scheduled=task.is_scheduled,
        cron_expression=task.cron_expression
    )

    task_id = db.add_task(sync_task)

    # Planifier si nécessaire
    if task.is_scheduled and task.cron_expression:
        created_task = db.get_task(task_id)
        scheduler.schedule_task(created_task)

    return {"id": task_id, "message": "Task created"}


@app.put("/api/tasks/{task_id}")
async def update_task(task_id: int, task: TaskUpdate):
    """Met à jour une tâche"""
    existing = db.get_task(task_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Task not found")

    # Mettre à jour les champs
    if task.name is not None:
        existing.name = task.name
    if task.server_id is not None:
        existing.server_id = task.server_id
    if task.local_path is not None:
        existing.local_path = task.local_path
    if task.remote_path is not None:
        existing.remote_path = task.remote_path
    if task.direction is not None:
        existing.direction = task.direction
    if task.delete_orphaned is not None:
        existing.delete_orphaned = task.delete_orphaned
    if task.exclude_patterns is not None:
        existing.exclude_patterns = task.exclude_patterns
    if task.is_scheduled is not None:
        existing.is_scheduled = task.is_scheduled
    if task.cron_expression is not None:
        existing.cron_expression = task.cron_expression
    if task.is_active is not None:
        existing.is_active = task.is_active

    db.update_task(existing)

    # Replanifier si nécessaire
    if existing.is_scheduled and existing.cron_expression:
        scheduler.schedule_task(existing)
    else:
        scheduler.unschedule_task(task_id)

    return {"message": "Task updated"}


@app.delete("/api/tasks/{task_id}")
async def delete_task(task_id: int):
    """Supprime une tâche"""
    scheduler.unschedule_task(task_id)
    if db.delete_task(task_id):
        return {"message": "Task deleted"}
    raise HTTPException(status_code=404, detail="Task not found")


@app.post("/api/tasks/{task_id}/run")
async def run_task(task_id: int):
    """Exécute une tâche maintenant"""
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    scheduler.execute_task_async(task_id)
    return {"message": "Task started"}


@app.post("/api/tasks/{task_id}/toggle")
async def toggle_task(task_id: int):
    """Active/désactive une tâche"""
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    task.is_active = not task.is_active
    db.update_task(task)

    if task.is_active and task.is_scheduled:
        scheduler.schedule_task(task)
    else:
        scheduler.unschedule_task(task_id)

    return {"active": task.is_active}


# ============== API Routes - Stats ==============

@app.get("/api/stats")
async def get_stats():
    """Récupère les statistiques"""
    servers = db.get_all_servers()
    tasks = db.get_all_tasks()
    logs = db.get_recent_logs(limit=1000)

    total_bytes = sum(log.bytes_transferred for log in logs)
    total_files = sum(log.files_transferred for log in logs)

    return {
        "servers_count": len(servers),
        "servers_active": sum(1 for s in servers if s.is_active),
        "tasks_count": len(tasks),
        "tasks_active": sum(1 for t in tasks if t.is_active),
        "total_bytes_transferred": total_bytes,
        "total_files_transferred": total_files,
        "running_tasks": len(scheduler.get_running_tasks())
    }


def start_web_server():
    """Démarre le serveur web de configuration"""
    uvicorn.run(
        app,
        host=settings.web_host,
        port=settings.web_port,
        log_level="info"
    )


if __name__ == "__main__":
    start_web_server()
