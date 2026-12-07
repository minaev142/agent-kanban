import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import uuid
import webbrowser
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import date, datetime, timezone
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from kimi_client import KimiClient, KimiError

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "kanban.json"
PROJECTS_FILE = ROOT / "kanban_projects.json"
NOTIFICATIONS_FILE = ROOT / "kanban_notifications.json"
DEFAULT_PROJECT_ID = "smartcom"
DEFAULT_MODEL = "kimi-code/k3.1-pro"
DEFAULT_PERMISSION_MODE = "yolo"
PAGE_FILE = ROOT / "kanban.html"
CSS_FILE = ROOT / "kanban.css"
JS_FILE = ROOT / "kanban.js"
WS_BRIDGE_FILE = ROOT / "kimi_ws_bridge.cjs"
PLANTUML_JAR = ROOT / "vendor" / "plantuml.jar"
DATA_LOCK = threading.Lock()
PROJECTS_LOCK = threading.Lock()
NOTIFICATIONS_LOCK = threading.Lock()
STREAM_CONDITION = threading.Condition()
STREAM_EVENTS = []
STREAM_SEQUENCE = 0
KIMI_START_LOCK = threading.Lock()
PATH_DIALOG_LOCK = threading.Lock()
SESSION_LOCKS = defaultdict(threading.Lock)
PROJECT_CONTEXT = threading.local()
MAX_JSON_SIZE = 4 * 1024 * 1024
MAX_UPLOAD_SIZE = 50 * 1024 * 1024
PATH_DIALOG_SCRIPT = r"""
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Windows.Forms
$kind = $env:KANBAN_PATH_DIALOG_KIND
$initialPath = $env:KANBAN_PATH_DIALOG_INITIAL
$dialog = $null
if ($kind -eq "directory") {
    $dialog = [System.Windows.Forms.FolderBrowserDialog]::new()
    $dialog.Description = "Выберите папку"
    $dialog.ShowNewFolderButton = $false
    if ($initialPath -and [System.IO.File]::Exists($initialPath)) {
        $initialPath = [System.IO.Path]::GetDirectoryName($initialPath)
    }
    if ($initialPath -and [System.IO.Directory]::Exists($initialPath)) {
        $dialog.SelectedPath = $initialPath
    }
}
else {
    $dialog = [System.Windows.Forms.OpenFileDialog]::new()
    $dialog.CheckFileExists = $true
    $dialog.CheckPathExists = $true
    $dialog.Multiselect = $false
    $dialog.RestoreDirectory = $true
    switch ($kind) {
        "markdown" {
            $dialog.Title = "Выберите Markdown-файл"
            $dialog.Filter = "Markdown-файлы (*.md;*.markdown;*.mdx)|*.md;*.markdown;*.mdx"
        }
        "plantuml" {
            $dialog.Title = "Выберите PlantUML-файл"
            $dialog.Filter = "PlantUML-файлы (*.puml)|*.puml"
        }
        "kanban" {
            $dialog.Title = "Выберите kanban.json"
            $dialog.Filter = "Канбан-доска (kanban.json)|kanban.json"
        }
    }
    if ($initialPath -and [System.IO.File]::Exists($initialPath)) {
        $dialog.FileName = [System.IO.Path]::GetFileName($initialPath)
        $initialPath = [System.IO.Path]::GetDirectoryName($initialPath)
    }
    if ($initialPath -and [System.IO.Directory]::Exists($initialPath)) {
        $dialog.InitialDirectory = $initialPath
    }
}
$owner = [System.Windows.Forms.Form]::new()
try {
    $owner.TopMost = $true
    $owner.ShowInTaskbar = $false
    $owner.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::None
    $owner.StartPosition = [System.Windows.Forms.FormStartPosition]::CenterScreen
    $owner.Width = 1
    $owner.Height = 1
    $owner.Show()
    $owner.Activate()
    $result = $dialog.ShowDialog($owner)
    $selectedPath = if ($kind -eq "directory") { $dialog.SelectedPath } else { $dialog.FileName }
    if ($result -eq [System.Windows.Forms.DialogResult]::OK -and $selectedPath) {
        [Console]::Out.Write((@{ path = $selectedPath; cancelled = $false } | ConvertTo-Json -Compress))
    }
    else {
        [Console]::Out.Write((@{ path = ""; cancelled = $true } | ConvertTo-Json -Compress))
    }
}
finally {
    $dialog.Dispose()
    $owner.Dispose()
}
"""
DEFAULT_COLUMNS = [
    "Выполняется",
    "На паузе",
    "Готово",
    "Черновик",
    "Готово к запуску",
    "Требуется действие",
    "На проверке",
    "Заблокировано",
]
KIMI = KimiClient()
KIMI_CLIENTS = {KIMI.base_url: KIMI}
KIMI_PROCESS = None


def utcnow():
    return datetime.now(timezone.utc).isoformat()


def next_card_id(data, kind):
    prefix = "EPIC" if kind == "epic" else "KAN"
    pattern = re.compile(rf"^{prefix}-(\d+)$")
    numbers = [
        int(match.group(1))
        for card in data["cards"]
        if (match := pattern.match(str(card.get("id", ""))))
    ]
    return f"{prefix}-{max(numbers, default=0) + 1}"


def next_group_id(data):
    numbers = [
        int(match.group(1))
        for group in data.get("groups", [])
        if (match := re.match(r"^gr-(\d+)$", str(group.get("id", ""))))
    ]
    return f"gr-{max(numbers, default=0) + 1}"


def workspace_key(path):
    return os.path.normcase(str(Path(path).resolve()))


def is_workspace_link(path):
    junction = getattr(path, "is_junction", None)
    return path.is_symlink() or bool(junction and junction())


def discover_workspace_paths(root):
    root = Path(root).expanduser().resolve()
    workspaces = [str(root)]
    links_root = root / "workspaces"
    if not links_root.is_dir() or is_workspace_link(links_root):
        return workspaces
    for link in sorted(links_root.iterdir(), key=lambda item: item.name.lower()):
        if not is_workspace_link(link):
            continue
        target = link.resolve()
        if target.is_dir() and workspace_key(target) != workspace_key(root):
            workspaces.append(str(target))
    return workspaces


def merge_workspace_paths(*groups):
    workspaces = []
    keys = set()
    for group in groups:
        for value in group:
            path = str(Path(value).expanduser().resolve())
            key = workspace_key(path)
            if key not in keys:
                keys.add(key)
                workspaces.append(path)
    return workspaces


def create_workspace_link(link, target):
    target = Path(target).resolve()
    if not target.is_dir():
        raise ValueError(f"Рабочая директория не существует: {target}")
    if os.name == "nt":
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=15,
        )
        if result.returncode != 0:
            details = (result.stderr or result.stdout).strip()
            raise OSError(f"Не удалось создать junction {link}: {details or 'mklink завершился с ошибкой'}")
    else:
        os.symlink(target, link, target_is_directory=True)
    if not is_workspace_link(link) or workspace_key(link) != workspace_key(target):
        raise OSError(f"Связь воркспейса создана некорректно: {link}")


def remove_workspace_link(link):
    if link.is_symlink():
        link.unlink()
    elif is_workspace_link(link):
        os.rmdir(link)


def workspace_link_name(target, occupied):
    base = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", Path(target).name).strip(" .") or "workspace"
    if base.upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{number}" for number in range(1, 10)), *(f"LPT{number}" for number in range(1, 10))}:
        base = f"_{base}"
    candidate = base
    if candidate.casefold() in occupied:
        digest = uuid.uuid5(uuid.NAMESPACE_URL, workspace_key(target)).hex[:8]
        candidate = f"{base}-{digest}"
    number = 2
    while candidate.casefold() in occupied:
        candidate = f"{base}-{digest}-{number}"
        number += 1
    occupied.add(candidate.casefold())
    return candidate


def sync_project_workspaces(root, workspaces):
    root = Path(root).expanduser().resolve()
    workspaces = merge_workspace_paths([str(root)], workspaces)
    for target in workspaces:
        if not Path(target).is_dir():
            raise ValueError(f"Рабочая директория не существует: {target}")
    links_root = root / "workspaces"
    if os.path.lexists(links_root) and (not links_root.is_dir() or is_workspace_link(links_root)):
        raise ConflictError(f"Каталог {links_root} должен быть обычным каталогом, не файлом или связью")
    links_root.mkdir(exist_ok=True)

    entries = list(links_root.iterdir())
    occupied = {entry.name.casefold() for entry in entries}
    existing = {}
    duplicates = set()
    for link in entries:
        if not is_workspace_link(link):
            continue
        key = workspace_key(link)
        if key in existing:
            duplicates.add(link.name)
        else:
            existing[key] = link

    desired = {workspace_key(target): target for target in workspaces if workspace_key(target) != workspace_key(root)}
    keep = set()
    created = []
    removed = []
    try:
        for key, target in desired.items():
            link = existing.get(key)
            if link:
                keep.add(link.name)
                continue
            name = workspace_link_name(target, occupied)
            link = links_root / name
            create_workspace_link(link, target)
            created.append(link)
            keep.add(name)
        for link in existing.values():
            if link.name in keep:
                continue
            target = str(link.resolve())
            remove_workspace_link(link)
            removed.append((link, target))
        for name in duplicates:
            link = links_root / name
            if name in keep:
                continue
            target = str(link.resolve())
            remove_workspace_link(link)
            removed.append((link, target))
    except Exception:
        for link in created:
            try:
                remove_workspace_link(link)
            except OSError:
                pass
        for link, target in removed:
            try:
                create_workspace_link(link, target)
            except OSError:
                pass
        raise


def normalize_project(project):
    if not isinstance(project, dict):
        raise ValueError("Каждый проект в реестре должен быть объектом")
    raw_root = str(project.get("root") or "").strip()
    if not raw_root:
        raise ValueError("У проекта не указан основной воркспейс")
    normalized = dict(project)
    root = str(Path(raw_root).expanduser().resolve())
    raw_workspaces = project.get("workspaces", [root])
    if not isinstance(raw_workspaces, list) or not raw_workspaces:
        raise ValueError(f"У проекта {project.get('id', '')} должен быть хотя бы один воркспейс")
    workspaces = []
    keys = set()
    for value in raw_workspaces:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Путь к воркспейсу должен быть непустой строкой")
        path = str(Path(value).expanduser().resolve())
        key = workspace_key(path)
        if key in keys:
            raise ValueError(f"Воркспейс повторяется: {path}")
        keys.add(key)
        workspaces.append(path)
    if workspace_key(root) not in keys:
        root = workspaces[0]
    workspaces = merge_workspace_paths(workspaces, discover_workspace_paths(root))
    normalized["root"] = root
    normalized["workspaces"] = workspaces
    return normalized


def load_projects():
    if PROJECTS_FILE.exists():
        projects = json.loads(PROJECTS_FILE.read_text(encoding="utf-8"))
    else:
        projects = [{"id": DEFAULT_PROJECT_ID, "name": "SmartCom / ProSpace", "root": str(ROOT), "dataFile": str(DATA_FILE)}]
    if not isinstance(projects, list) or not projects:
        raise ValueError("Реестр проектов пуст или имеет неверный формат")
    return [normalize_project(project) for project in projects]


def current_project():
    project = getattr(PROJECT_CONTEXT, "value", None)
    if project:
        return project
    return next(item for item in load_projects() if item["id"] == DEFAULT_PROJECT_ID)


def current_project_root():
    return current_project()["root"]


def select_project(project_id):
    selected_id = project_id or DEFAULT_PROJECT_ID
    project = next((item for item in load_projects() if item["id"] == selected_id), None)
    if not project:
        raise NotFoundError(f"Проект не найден: {selected_id}")
    PROJECT_CONTEXT.value = project


def write_projects(projects):
    content = f"{json.dumps(projects, ensure_ascii=False, indent=2)}\n".encode("utf-8")
    temporary = PROJECTS_FILE.with_suffix(".json.tmp")
    temporary.write_bytes(content)
    temporary.replace(PROJECTS_FILE)


def normalize_workspaces(values):
    if not isinstance(values, list) or not values:
        raise ValueError("Укажите хотя бы один воркспейс")
    workspaces = []
    keys = set()
    for value in values:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Путь к воркспейсу должен быть непустой строкой")
        path = Path(value).expanduser().resolve()
        if not path.is_dir():
            raise ValueError(f"Рабочая директория не существует: {path}")
        key = workspace_key(path)
        if key in keys:
            raise ValueError(f"Воркспейс повторяется: {path}")
        keys.add(key)
        workspaces.append(str(path))
    return workspaces


def next_project_id(payload, projects):
    requested_id = str(payload.get("id") or "").strip().lower()
    if requested_id and not re.fullmatch(r"[a-z0-9][a-z0-9-]*", requested_id):
        raise ValueError("ID проекта может содержать только латинские буквы, цифры и дефис")
    if requested_id and any(item["id"] == requested_id for item in projects):
        raise ConflictError(f"Проект с ID {requested_id} уже существует")
    if requested_id:
        return requested_id
    number = 1
    while any(item["id"] == f"project-{number}" for item in projects):
        number += 1
    return f"project-{number}"


def write_project_board(path, data):
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def create_project(payload, projects):
    workspaces = normalize_workspaces(payload.get("workspaces"))
    raw_root = str(payload.get("root") or workspaces[0]).strip()
    root = str(Path(raw_root).expanduser().resolve())
    if workspace_key(root) not in {workspace_key(path) for path in workspaces}:
        raise ValueError("Основной воркспейс должен входить в список подключённых")
    workspaces = [root] + [path for path in workspaces if workspace_key(path) != workspace_key(root)]
    previous_workspaces = discover_workspace_paths(root)
    workspaces = merge_workspace_paths(workspaces, previous_workspaces)

    path = Path(root) / "kanban.json"
    existing = next((item for item in projects if workspace_key(item["dataFile"]) == workspace_key(path)), None)
    if existing:
        raise ConflictError(f"Доска уже подключена к проекту {existing['name']}: {path}")
    project_id = next_project_id(payload, projects)

    requested_name = str(payload.get("name") or "").strip()
    default_name = requested_name or Path(root).name or root
    created = not path.exists()
    if created:
        data = {
            "project": default_name,
            "updated": date.today().isoformat(),
            "note": "",
            "columns": list(DEFAULT_COLUMNS),
            "cards": [],
            "groups": [],
            "revision": 0,
        }
        validate(data)
        write_project_board(path, data)
    else:
        if not path.is_file():
            raise ValueError(f"Путь доски не является файлом: {path}")
        data = json.loads(path.read_text(encoding="utf-8"))
        ensure_schema(data, workspace_root=root)
        validate(data)
        data["updated"] = date.today().isoformat()
        data["revision"] = data.get("revision", 0) + 1
        write_project_board(path, data)

    entry = {
        "id": project_id,
        "name": requested_name or str(data.get("project") or default_name).strip(),
        "root": root,
        "dataFile": str(path),
        "workspaces": workspaces,
    }
    projects.append(entry)
    try:
        sync_project_workspaces(root, workspaces)
        write_projects(projects)
    except Exception:
        try:
            sync_project_workspaces(root, previous_workspaces)
        except Exception:
            pass
        if created:
            path.unlink(missing_ok=True)
        raise
    return {"projects": projects, "project": entry, "created": True}


def connect_project(payload, projects):
    raw_path = str(payload.get("path") or "").strip()
    if not raw_path:
        raise ValueError("Укажите путь к проекту или kanban.json")
    path = Path(raw_path).expanduser()
    if path.is_dir():
        path = path / "kanban.json"
    path = path.resolve()
    if not path.is_file():
        raise ValueError(f"Файл доски не найден: {path}")

    existing = next((item for item in projects if workspace_key(item["dataFile"]) == workspace_key(path)), None)
    if existing:
        return {"projects": projects, "project": existing, "created": False}

    data = json.loads(path.read_text(encoding="utf-8"))
    ensure_schema(data, workspace_root=str(path.parent))
    validate(data)
    data["updated"] = date.today().isoformat()
    data["revision"] = data.get("revision", 0) + 1
    write_project_board(path, data)
    entry = {
        "id": next_project_id(payload, projects),
        "name": str(payload.get("name") or data["project"]).strip(),
        "root": str(path.parent),
        "dataFile": str(path),
        "workspaces": discover_workspace_paths(path.parent),
    }
    projects.append(entry)
    write_projects(projects)
    return {"projects": projects, "project": entry, "created": False}


def register_project(payload):
    with PROJECTS_LOCK:
        projects = load_projects()
        if "workspaces" in payload:
            return create_project(payload, projects)
        return connect_project(payload, projects)


def update_project_workspaces(payload):
    workspaces = normalize_workspaces(payload.get("workspaces"))
    raw_root = str(payload.get("root") or workspaces[0]).strip()
    root = str(Path(raw_root).expanduser().resolve())
    if workspace_key(root) not in {workspace_key(path) for path in workspaces}:
        raise ValueError("Основной воркспейс должен входить в список подключённых")
    workspaces = [root] + [path for path in workspaces if workspace_key(path) != workspace_key(root)]

    with PROJECTS_LOCK:
        projects = load_projects()
        index = next((index for index, item in enumerate(projects) if item["id"] == current_project()["id"]), None)
        if index is None:
            raise NotFoundError("Проект не найден")
        previous = projects[index]
        previous_by_key = {workspace_key(path): path for path in previous["workspaces"]}
        remaining = {workspace_key(path) for path in workspaces}
        removed = [path for key, path in previous_by_key.items() if key not in remaining]
        if removed:
            cards = read_board()["cards"]
            for path in removed:
                used = [card["id"] for card in cards if card.get("workspace") and workspace_key(card["workspace"]) == workspace_key(path)]
                if used:
                    raise ConflictError(f"Воркспейс {path} используется карточками: {', '.join(used)}")
        entry = dict(previous)
        entry["root"] = root
        entry["workspaces"] = workspaces
        projects[index] = entry
        previous_root_workspaces = discover_workspace_paths(root)
        try:
            sync_project_workspaces(root, workspaces)
            write_projects(projects)
        except Exception:
            try:
                sync_project_workspaces(root, previous_root_workspaces)
                if workspace_key(previous["root"]) != workspace_key(root):
                    sync_project_workspaces(previous["root"], previous["workspaces"])
            except Exception:
                pass
            raise
        PROJECT_CONTEXT.value = entry
        return {"projects": projects, "project": entry}


def skill_metadata(path):
    text = path.read_text(encoding="utf-8")
    name_match = re.search(r"(?m)^name:\s*[\"']?(.+?)[\"']?\s*$", text)
    description_match = re.search(r"(?m)^description:\s*[\"']?(.+?)[\"']?\s*$", text)
    name = name_match.group(1).strip() if name_match else path.parent.name
    if path.parent.name == "skills":
        name = path.stem
    description = description_match.group(1).strip() if description_match else ""
    if not description:
        description = next(
            (line.strip() for line in text.splitlines() if line.strip() and line.strip() != "---" and not line.startswith(("name:", "description:"))),
            "",
        )
    return name, description


def list_project_skills():
    root = Path(current_project_root())
    items = []
    for relative in (".agents/skills", ".kimi-code/skills"):
        source_dir = root / relative
        if not source_dir.is_dir():
            continue
        for entry in sorted(source_dir.iterdir(), key=lambda item: item.name.lower()):
            skill_file = entry / "SKILL.md" if entry.is_dir() else entry
            if entry.is_dir() and not skill_file.is_file():
                continue
            if not entry.is_dir() and entry.suffix.lower() != ".md":
                continue
            name, description = skill_metadata(skill_file)
            items.append(
                {
                    "name": name,
                    "description": description,
                    "path": str(skill_file),
                    "directory": relative,
                    "kind": "directory" if entry.is_dir() else "file",
                }
            )
    return items


def add_project_skill(payload):
    raw_path = str(payload.get("path") or "").strip()
    if not raw_path:
        raise ValueError("Укажите путь к каталогу со SKILL.md")
    source = Path(raw_path).expanduser().resolve()
    if source.is_file() and source.name.lower() == "skill.md":
        source = source.parent
    if not source.is_dir() or not (source / "SKILL.md").is_file():
        raise ValueError("В каталоге должен находиться файл SKILL.md")
    name, _ = skill_metadata(source / "SKILL.md")
    target_name = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-.")
    if not target_name:
        target_name = re.sub(r"[^A-Za-z0-9._-]+", "-", source.name).strip("-.")
    if not target_name:
        target_name = f"skill-{uuid.uuid4().hex[:8]}"
    if not re.fullmatch(r"[A-Za-z0-9._-]+", target_name):
        raise ValueError("Не удалось сформировать безопасное имя каталога")
    target_root = Path(current_project_root()) / ".agents" / "skills"
    target = target_root / target_name
    if target.exists():
        raise ConflictError(f"Skill уже существует: {target}")
    if target.is_relative_to(source):
        raise ValueError("Каталог назначения не должен находиться внутри исходного каталога")
    target_root.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copytree(source, target)
    except Exception:
        if target.exists():
            shutil.rmtree(target)
        raise
    return {"items": list_project_skills(), "added": name, "path": str(target / "SKILL.md")}


def project_mcp_file():
    return Path(current_project_root()) / ".kimi-code" / "mcp.json"


def read_project_mcp():
    path = project_mcp_file()
    if not path.exists():
        return {"mcpServers": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data.get("mcpServers"), dict):
        raise ValueError(f"Некорректный MCP-конфиг: {path}")
    return data


def list_project_mcp():
    path = project_mcp_file()
    items = []
    for name, config in read_project_mcp()["mcpServers"].items():
        transport = config.get("transport") or config.get("type") or ("http" if config.get("url") else "stdio")
        items.append(
            {
                "name": name,
                "transport": transport,
                "enabled": config.get("enabled", True),
                "target": config.get("url") or config.get("command") or "",
                "path": str(path),
            }
        )
    return items


def write_project_mcp(data):
    path = project_mcp_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def update_project_mcp(payload):
    name = str(payload.get("name") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
        raise ValueError("Некорректное имя MCP-сервера")
    data = read_project_mcp()
    servers = data["mcpServers"]
    action = payload.get("action", "upsert")
    if action == "delete":
        if name not in servers:
            raise NotFoundError("MCP-сервер не найден")
        del servers[name]
    elif action == "toggle":
        if name not in servers:
            raise NotFoundError("MCP-сервер не найден")
        servers[name]["enabled"] = bool(payload.get("enabled"))
    elif action == "upsert":
        transport = payload.get("transport", "http")
        target = str(payload.get("target") or "").strip()
        if not target:
            raise ValueError("Укажите URL или команду MCP-сервера")
        config = dict(servers.get(name, {}))
        if transport == "http":
            if not re.match(r"^https?://", target):
                raise ValueError("HTTP MCP-сервер должен начинаться с http:// или https://")
            config.pop("command", None)
            config.pop("args", None)
            config.pop("transport", None)
            config["url"] = target
            token_variable = str(payload.get("bearerTokenEnvVar") or "").strip()
            if token_variable:
                config["bearerTokenEnvVar"] = token_variable
            else:
                config.pop("bearerTokenEnvVar", None)
        elif transport == "stdio":
            args = payload.get("args") or []
            if not isinstance(args, list) or any(not isinstance(item, str) for item in args):
                raise ValueError("Аргументы команды должны быть списком строк")
            config.pop("url", None)
            config.pop("bearerTokenEnvVar", None)
            config.pop("transport", None)
            config["command"] = target
            config["args"] = args
        elif transport == "sse":
            config.pop("command", None)
            config.pop("args", None)
            config["url"] = target
            config["transport"] = "sse"
        else:
            raise ValueError("Некорректный транспорт MCP")
        config["enabled"] = bool(payload.get("enabled", True))
        servers[name] = config
    else:
        raise ValueError("Неизвестное действие с MCP-сервером")
    write_project_mcp(data)
    return {"items": list_project_mcp(), "name": name}


def test_project_mcp(payload):
    name = str(payload.get("name") or "")
    if name not in read_project_mcp()["mcpServers"]:
        raise NotFoundError("MCP-сервер не найден")
    result = preferred_kimi().post(
        "/api/v1/mcp/servers:test",
        {"name": name, "cwd": current_project_root()},
        timeout=90,
    )
    output = str(result.get("output") or "")
    output = re.sub(r"(?i)postgres(?:ql)?://\S+", "[database-uri-redacted]", output)
    output = re.sub(r"(?i)(token|password|secret)(\s*[:=]\s*)\S+", r"\1\2[redacted]", output)
    return {"name": name, "success": bool(result.get("success")), "output": output[:10000]}


def markdown_file_path(value):
    if not value:
        raise ValueError("Укажите путь к Markdown-файлу")
    path = Path(str(value)).expanduser()
    if not path.is_absolute():
        path = Path(current_project_root()) / path
    path = path.resolve()
    if path.suffix.lower() not in (".md", ".markdown", ".mdx"):
        raise ValueError("Поддерживаются только .md, .markdown и .mdx файлы")
    return path


def read_markdown_file(path_value):
    path = markdown_file_path(path_value)
    if not path.is_file():
        raise NotFoundError(f"Markdown-файл не найден: {path}")
    if path.stat().st_size > 4 * 1024 * 1024:
        raise ValueError("Markdown-файл превышает 4 МБ")
    return {"path": str(path), "name": path.name, "content": path.read_text(encoding="utf-8")}


def write_markdown_file(payload):
    path = markdown_file_path(payload.get("path"))
    if not path.is_file():
        raise NotFoundError(f"Markdown-файл не найден: {path}")
    content = payload.get("content")
    if not isinstance(content, str):
        raise ValueError("Содержимое документа должно быть строкой")
    if len(content.encode("utf-8")) > 8 * 1024 * 1024:
        raise ValueError("Markdown-файл превышает 8 МБ")
    backup = path.with_suffix(path.suffix + ".bak")
    backup.write_bytes(path.read_bytes())
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)
    return {"path": str(path), "backup": str(backup), "content": content}


def plantuml_file_path(value):
    if not value:
        raise ValueError("Укажите путь к PlantUML-файлу")
    path = Path(str(value)).expanduser()
    if not path.is_absolute():
        path = Path(current_project_root()) / path
    path = path.resolve()
    if path.suffix.lower() != ".puml":
        raise ValueError("Поддерживаются только .puml файлы")
    return path


def read_plantuml_file(path_value):
    path = plantuml_file_path(path_value)
    if not path.is_file():
        raise NotFoundError(f"PlantUML-файл не найден: {path}")
    if path.stat().st_size > 4 * 1024 * 1024:
        raise ValueError("PlantUML-файл превышает 4 МБ")
    return {"path": str(path), "name": path.name, "content": path.read_text(encoding="utf-8")}


def write_plantuml_file(payload):
    path = plantuml_file_path(payload.get("path"))
    if not path.is_file():
        raise NotFoundError(f"PlantUML-файл не найден: {path}")
    content = payload.get("content")
    if not isinstance(content, str):
        raise ValueError("Содержимое PlantUML должно быть строкой")
    if len(content.encode("utf-8")) > 4 * 1024 * 1024:
        raise ValueError("PlantUML-файл превышает 4 МБ")
    backup = path.with_suffix(path.suffix + ".bak")
    backup.write_bytes(path.read_bytes())
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)
    return {"path": str(path), "backup": str(backup), "content": content}


def select_path(payload):
    kind = str(payload.get("kind") or "")
    if kind not in {"directory", "markdown", "plantuml", "kanban"}:
        raise ValueError("Неизвестный тип выбора пути")
    if os.name != "nt":
        raise ValueError("Нативный выбор пути поддерживается только в Windows")
    initial_path = str(payload.get("initialPath") or "").strip()
    if len(initial_path) > 4000:
        raise ValueError("Начальный путь слишком длинный")
    environment = os.environ.copy()
    environment["KANBAN_PATH_DIALOG_KIND"] = kind
    environment["KANBAN_PATH_DIALOG_INITIAL"] = initial_path
    with PATH_DIALOG_LOCK:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-STA", "-Command", PATH_DIALOG_SCRIPT],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=environment,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    if result.returncode != 0:
        details = (result.stderr or result.stdout).strip()
        raise ValueError(f"Не удалось открыть диалог выбора пути: {details[:2000] or 'PowerShell завершился с ошибкой'}")
    try:
        selection = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise ValueError("Диалог выбора пути вернул некорректный результат") from error
    if selection.get("cancelled"):
        return {"path": "", "cancelled": True}
    raw_path = str(selection.get("path") or "").strip()
    if not raw_path:
        raise ValueError("Диалог выбора пути не вернул путь")
    path = Path(raw_path).expanduser().resolve()
    if kind == "directory":
        if not path.is_dir():
            raise ValueError(f"Каталог не найден: {path}")
    elif kind == "markdown":
        path = markdown_file_path(str(path))
        if not path.is_file():
            raise ValueError(f"Markdown-файл не найден: {path}")
    elif kind == "plantuml":
        path = plantuml_file_path(str(path))
        if not path.is_file():
            raise ValueError(f"PlantUML-файл не найден: {path}")
    elif path.name.lower() != "kanban.json" or not path.is_file():
        raise ValueError("Выберите существующий файл kanban.json")
    return {"path": str(path), "cancelled": False}


def render_plantuml(payload):
    source = payload.get("source") or ""
    if not source.strip():
        raise ValueError("Пустой PlantUML-код")
    if len(source.encode("utf-8")) > 200000:
        raise ValueError("PlantUML-код превышает 200 КБ")
    if re.search(r"(?im)^\s*!(include|import|load|theme)\b", source):
        raise ValueError("Внешние include/import/load/theme в PlantUML запрещены")
    if not PLANTUML_JAR.is_file():
        raise ValueError(f"Не найден {PLANTUML_JAR}")
    try:
        result = subprocess.run(
            ["java", "-Dfile.encoding=UTF-8", "-jar", str(PLANTUML_JAR), "-tsvg", "-charset", "UTF-8", "-pipe"],
            input=source.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=30,
            cwd=ROOT,
        )
    except subprocess.TimeoutExpired as error:
        raise ValueError("PlantUML превысил время рендеринга") from error
    if result.returncode != 0:
        details = result.stderr.decode("utf-8", errors="replace")[:1000]
        raise ValueError(f"Ошибка PlantUML: {details or 'не удалось создать SVG'}")
    if len(result.stdout) > 20 * 1024 * 1024:
        raise ValueError("Изображение PlantUML превышает 20 МБ")
    try:
        root = ET.fromstring(result.stdout.decode("utf-8"))
    except (ET.ParseError, UnicodeDecodeError) as error:
        raise ValueError("PlantUML вернул некорректный SVG") from error
    for parent in root.iter():
        for child in list(parent):
            if child.tag.rsplit("}", 1)[-1].lower() in ("script", "foreignobject"):
                parent.remove(child)
        for element in list(parent):
            for key, value in list(element.attrib.items()):
                if key.lower().startswith("on"):
                    del element.attrib[key]
                elif key.lower().endswith("href") and value.strip().lower().startswith(("javascript:", "data:text/html")):
                    del element.attrib[key]
    svg = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return {"image": base64.b64encode(svg).decode("ascii"), "mediaType": "image/svg+xml"}


def ensure_schema(data, workspace_root=None):
    data.setdefault("revision", 0)
    columns = data.get("columns")
    if not isinstance(columns, list) or not columns:
        columns = list(DEFAULT_COLUMNS)
        data["columns"] = columns
    if "В работе" in columns:
        columns[columns.index("В работе")] = "Выполняется"
    for column in DEFAULT_COLUMNS:
        if column not in columns:
            columns.append(column)
    column_order = {column: index for index, column in enumerate(DEFAULT_COLUMNS)}
    columns.sort(key=lambda column: column_order.get(column, len(column_order)))
    data.setdefault("cards", [])
    data.setdefault("groups", [])

    for card in data["cards"]:
        if card.get("column") == "В работе":
            card["column"] = "Выполняется"
        kind = card.get("kind") if card.get("kind") in ("epic", "task") else "task"
        card["kind"] = kind
        if not card.get("id"):
            card["id"] = next_card_id(data, kind)
        card.setdefault("epicId", None)
        card.setdefault("groupId", None)
        card.setdefault("workspace", workspace_root or current_project_root())
        card.setdefault("acceptanceCriteria", [])
        card.setdefault("attachments", [])
        card.setdefault("previousSessions", [])
        card.setdefault("period", "")
        card.setdefault("sessions", 0)
        card.setdefault("summary", "")
        card.setdefault("sessionsRef", "")
        execution = card.setdefault("execution", {})
        execution.setdefault("sessionId", None)
        execution.setdefault("apiBaseUrl", "")
        execution.setdefault("status", "not_started")
        execution.setdefault("resultSummary", "")
        execution.setdefault("error", None)
        execution.setdefault("errorDetails", None)
        execution.setdefault("failedAt", None)
        execution.setdefault("lastPrompt", "")
        execution.setdefault("lastSessionUpdatedAt", "")
        if not execution.get("permissionMode"):
            execution["permissionMode"] = DEFAULT_PERMISSION_MODE
        execution.setdefault("planMode", False)
        execution.setdefault("acceptanceStage", "")
        if not execution.get("model"):
            execution["model"] = DEFAULT_MODEL
        if kind == "task" and card.get("epicId"):
            execution.setdefault("contextSyncedAt", None)
            execution.setdefault("forkedFrom", None)
            execution.setdefault("forkSourceVersion", None)
    return data


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("JSON должен содержать объект доски")
    if not isinstance(data.get("project"), str) or not data["project"].strip():
        raise ValueError("Укажите название проекта")
    columns = data.get("columns")
    if not isinstance(columns, list) or not columns:
        raise ValueError("Доска должна содержать хотя бы одну колонку")
    if any(not isinstance(column, str) or not column.strip() for column in columns):
        raise ValueError("Названия колонок должны быть непустыми строками")
    if len(set(columns)) != len(columns):
        raise ValueError("Названия колонок должны быть уникальными")
    cards = data.get("cards")
    if not isinstance(cards, list):
        raise ValueError("Карточки должны быть списком")
    groups = data.get("groups", [])
    if not isinstance(groups, list):
        raise ValueError("Группы должны быть списком")
    group_ids = set()
    for group in groups:
        if not isinstance(group, dict):
            raise ValueError("Каждая группа должна быть объектом")
        if not isinstance(group.get("id"), str) or not group["id"]:
            raise ValueError("У каждой группы должен быть стабильный ID")
        if group["id"] in group_ids:
            raise ValueError(f"Повторяющийся ID группы: {group['id']}")
        if not isinstance(group.get("name"), str) or not group["name"].strip():
            raise ValueError("Названия групп должны быть непустыми строками")
        group_ids.add(group["id"])

    identifiers = set()
    for card in cards:
        if not isinstance(card, dict):
            raise ValueError("Каждая карточка должна быть объектом")
        if not isinstance(card.get("title"), str) or not card["title"].strip():
            raise ValueError("У каждой карточки должно быть название")
        if card.get("column") not in columns:
            raise ValueError(f"Неизвестная колонка у карточки «{card['title']}»")
        if card.get("kind") not in ("epic", "task"):
            raise ValueError("Тип карточки должен быть epic или task")
        identifier = card.get("id")
        if not isinstance(identifier, str) or not identifier:
            raise ValueError("У каждой карточки должен быть стабильный ID")
        if identifier in identifiers:
            raise ValueError(f"Повторяющийся ID карточки: {identifier}")
        identifiers.add(identifier)
        if card.get("epicId") == identifier:
            raise ValueError("Карточка не может быть собственным эпиком")
        if card["kind"] == "epic" and card.get("epicId"):
            raise ValueError("Эпик не может быть дочерней задачей")
        if not isinstance(card.get("sessions", 0), int) or card.get("sessions", 0) < 0:
            raise ValueError(f"Некорректное число сессий у карточки «{card['title']}»")
        if not isinstance(card.get("acceptanceCriteria"), list):
            raise ValueError("Критерии приёмки должны быть списком")
        if not isinstance(card.get("attachments"), list):
            raise ValueError("Вложения должны быть списком")
        if not isinstance(card.get("execution"), dict):
            raise ValueError("Состояние выполнения должно быть объектом")
        for field in ("period", "summary", "sessionsRef", "workspace"):
            if not isinstance(card.get(field, ""), str):
                raise ValueError(f"Поле {field} должно быть строкой")

    for card in cards:
        if card.get("groupId") and card["groupId"] not in group_ids:
            raise ValueError(f"Не найдена группа у карточки «{card['title']}»")
        if card.get("epicId"):
            parent = next((item for item in cards if item["id"] == card["epicId"]), None)
            if not parent or parent["kind"] != "epic":
                raise ValueError(f"Не найден эпик у карточки «{card['title']}»")


def read_board():
    data_file = Path(current_project()["dataFile"])
    with DATA_LOCK:
        data = json.loads(data_file.read_text(encoding="utf-8"))
        return ensure_schema(data)


def write_board(data, expected_revision=None):
    data_file = Path(current_project()["dataFile"])
    with DATA_LOCK:
        current = ensure_schema(json.loads(data_file.read_text(encoding="utf-8")))
        if expected_revision is not None and data.get("revision") != current.get("revision"):
            raise ConflictError("Доска изменилась в другом процессе. Обновите данные и повторите действие.")
        ensure_schema(data)
        validate(data)
        data["updated"] = date.today().isoformat()
        data["revision"] = current.get("revision", 0) + 1
        content = f"{json.dumps(data, ensure_ascii=False, indent=2)}\n".encode("utf-8")
        temporary = data_file.with_suffix(".json.tmp")
        temporary.write_bytes(content)
        temporary.replace(data_file)
        return data


def update_card(card_id, update):
    data = read_board()
    card = next((item for item in data["cards"] if item["id"] == card_id), None)
    if not card:
        raise NotFoundError("Карточка не найдена")
    previous = notification_card_snapshot(card)
    update(card, data)
    write_board(data, expected_revision=data.get("revision"))
    notify_card_change(current_project()["id"], previous, card)
    publish_stream_event("card", {"projectId": current_project()["id"], "card": card})
    return card


def find_card(data, card_id):
    card = next((item for item in data["cards"] if item["id"] == card_id), None)
    if not card:
        raise NotFoundError("Карточка не найдена")
    return card


EXECUTION_STATUS_LABELS = {
    "not_started": "Не запущено",
    "running": "Выполняется",
    "attention": "Требуется действие",
    "completed": "На проверке",
    "failed": "Ошибка",
    "cancelled": "Остановлено",
    "blocked": "Заблокировано",
}


def notification_card_snapshot(card):
    return {
        "id": card["id"],
        "title": card["title"],
        "column": card["column"],
        "status": card.get("execution", {}).get("status", "not_started"),
    }


def read_notifications():
    if not NOTIFICATIONS_FILE.exists():
        return []
    data = json.loads(NOTIFICATIONS_FILE.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Хранилище уведомлений имеет неверный формат")
    return data


def unread_notifications():
    with NOTIFICATIONS_LOCK:
        items = [item for item in read_notifications() if not item.get("readAt")]
    items.sort(key=lambda item: item.get("createdAt", ""), reverse=True)
    return {"items": items, "unreadCount": len(items)}


def publish_stream_event(event_type, payload):
    global STREAM_SEQUENCE
    with STREAM_CONDITION:
        STREAM_SEQUENCE += 1
        STREAM_EVENTS.append((STREAM_SEQUENCE, event_type, payload))
        del STREAM_EVENTS[:-200]
        STREAM_CONDITION.notify_all()


def publish_notifications():
    publish_stream_event("notifications", unread_notifications())


def append_notification(notification):
    with NOTIFICATIONS_LOCK:
        items = read_notifications()
        items.append(notification)
        content = f"{json.dumps(items[-2000:], ensure_ascii=False, indent=2)}\n".encode("utf-8")
        temporary = NOTIFICATIONS_FILE.with_suffix(".json.tmp")
        temporary.write_bytes(content)
        temporary.replace(NOTIFICATIONS_FILE)
    publish_notifications()


def notify_cli_connection(card):
    append_notification(
        {
            "id": f"notification-{uuid.uuid4().hex}",
            "projectId": current_project()["id"],
            "cardId": card["id"],
            "cardTitle": card["title"],
            "kind": "connection",
            "title": f"{card['id']} — {card['title']}",
            "message": f"Используется Kimi CLI вместо Kimi Code Desktop ({KIMI.base_url}). Сессия и диалог сохранены.",
            "createdAt": utcnow(),
            "readAt": None,
        }
    )


def notify_card_change(project_id, previous, card):
    current = notification_card_snapshot(card)
    if previous["column"] == current["column"] and previous["status"] == current["status"]:
        return
    action_required = current["status"] == "attention" and previous["status"] != "attention"
    if action_required:
        message = "Агент ожидает подтверждения действия или ответа на вопрос."
    elif previous["column"] != current["column"]:
        message = f"Статус: {previous['column']} → {current['column']}"
    else:
        previous_label = EXECUTION_STATUS_LABELS.get(previous["status"], previous["status"])
        current_label = EXECUTION_STATUS_LABELS.get(current["status"], current["status"])
        message = f"Состояние агента: {previous_label} → {current_label}"
    append_notification(
        {
            "id": f"notification-{uuid.uuid4().hex}",
            "projectId": project_id,
            "cardId": current["id"],
            "cardTitle": current["title"],
            "kind": "action_required" if action_required else "status",
            "title": f"{current['id']} — {current['title']}",
            "message": message,
            "createdAt": utcnow(),
            "readAt": None,
        }
    )


def mark_notifications_read(payload):
    notification_id = str(payload.get("id") or "").strip()
    mark_all = bool(payload.get("all"))
    if not notification_id and not mark_all:
        raise ValueError("Укажите уведомление или передайте all=true")
    with NOTIFICATIONS_LOCK:
        items = read_notifications()
        found = False
        read_at = utcnow()
        for item in items:
            if (mark_all or item.get("id") == notification_id) and not item.get("readAt"):
                item["readAt"] = read_at
                found = True
        if not notification_id or any(item.get("id") == notification_id for item in items):
            found = True
        if not found:
            raise NotFoundError("Уведомление не найдено")
        content = f"{json.dumps(items, ensure_ascii=False, indent=2)}\n".encode("utf-8")
        temporary = NOTIFICATIONS_FILE.with_suffix(".json.tmp")
        temporary.write_bytes(content)
        temporary.replace(NOTIFICATIONS_FILE)
    result = unread_notifications()
    publish_stream_event("notifications", result)
    return result


def monitor_agent_sessions():
    while True:
        try:
            projects = load_projects()
        except Exception:
            projects = []
        for project in projects:
            PROJECT_CONTEXT.value = project
            try:
                data = read_board()
                card_ids = [
                    card["id"]
                    for card in data["cards"]
                    if card.get("execution", {}).get("sessionId")
                    and card.get("execution", {}).get("status") in ("running", "attention")
                ]
                for card_id in card_ids:
                    try:
                        refresh_card(card_id)
                    except Exception:
                        pass
            except Exception:
                pass
            finally:
                PROJECT_CONTEXT.value = None
        time.sleep(3)


def kimi_for_base(base_url):
    if base_url not in KIMI_CLIENTS:
        KIMI_CLIENTS[base_url] = KimiClient(base_url)
    return KIMI_CLIENTS[base_url]


def preferred_kimi():
    desktop = KimiClient.discover_desktop()
    return kimi_for_base(desktop.base_url) if desktop else KIMI


def kimi_for_card(card):
    base_url = card["execution"].get("apiBaseUrl") or KIMI.base_url
    client = kimi_for_base(base_url)
    session_id = card["execution"].get("sessionId")
    if not session_id:
        return client
    try:
        client.health()
        return client
    except KimiError:
        pass

    candidates = []
    desktop = KimiClient.discover_desktop()
    if desktop:
        candidates.append(desktop)
    candidates.append(KIMI)
    for fallback in candidates:
        if fallback.base_url == client.base_url:
            continue
        try:
            fallback.get(f"/api/v1/sessions/{urllib.parse.quote(session_id)}", timeout=10)
        except KimiError:
            continue
        fallback = kimi_for_base(fallback.base_url)

        def rebind(target, _):
            target["execution"]["apiBaseUrl"] = fallback.base_url

        try:
            update_card(card["id"], rebind)
        except ConflictError:
            pass
        events_for_client(fallback).subscribe(session_id)
        if fallback.base_url == KIMI.base_url:
            notify_cli_connection(card)
        return fallback
    return client


class ConflictError(RuntimeError):
    pass


class NotFoundError(RuntimeError):
    pass


def kimi_available():
    if KimiClient.discover_desktop():
        return True
    try:
        KIMI.health()
        return True
    except KimiError:
        return False


def kimi_cli_available():
    try:
        KIMI.health()
        return True
    except KimiError:
        return False


def ensure_kimi():
    global KIMI_PROCESS
    if kimi_available():
        return
    with KIMI_START_LOCK:
        if kimi_available():
            return
        executable = shutil.which("kimi")
        if not executable:
            raise KimiError("Kimi Code CLI не найден. Установите @moonshot-ai/kimi-code")
        KIMI_PROCESS = subprocess.Popen(
            [executable, "web", "--no-open", "--port", "58627"],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(40):
            if kimi_available():
                return
            if KIMI_PROCESS.poll() is not None:
                break
            time.sleep(0.25)
        raise KimiError("Не удалось запустить Kimi Code. Проверьте установку и авторизацию")


class KimiEvents:
    def __init__(self, client=None):
        self.client = client or KIMI
        self.process = None
        self.lock = threading.Lock()
        self.interactions = {}
        self.subscriptions = set()

    def start(self):
        if self.process and self.process.poll() is None:
            return
        node = shutil.which("node")
        if not node:
            return
        environment = os.environ.copy()
        environment["KIMI_CODE_TOKEN"] = self.client.token()
        environment["KIMI_CODE_WS_URL"] = self.client.base_url.replace("http", "ws", 1) + "/api/v1/ws"
        self.process = subprocess.Popen(
            [node, str(WS_BRIDGE_FILE)],
            cwd=ROOT,
            env=environment,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        threading.Thread(target=self.read_events, daemon=True).start()
        for session_id in self.subscriptions:
            self.send_subscribe(session_id)

    def send_subscribe(self, session_id):
        if self.process and self.process.poll() is None:
            try:
                self.process.stdin.write(json.dumps({"type": "subscribe", "sessionId": session_id}) + "\n")
                self.process.stdin.flush()
            except (OSError, BrokenPipeError):
                pass

    def subscribe(self, session_id):
        with self.lock:
            self.subscriptions.add(session_id)
            self.start()
            self.send_subscribe(session_id)

    def read_events(self):
        process = self.process
        while process and process.poll() is None:
            line = process.stdout.readline()
            if not line:
                break
            try:
                event = json.loads(line)
            except ValueError:
                continue
            self.handle_event(event)

    def handle_event(self, event):
        if event.get("type") == "context" and event.get("agent_id") == "main":
            session_id = event.get("session_id")
            if not session_id:
                return
            try:
                used = max(0, int(event.get("context_tokens", 0)))
                limit = max(0, int(event.get("max_context_tokens", 0) or 0))
            except (TypeError, ValueError):
                return
            publish_stream_event(
                "context",
                {"sessionId": session_id, "context": {"used": used, "limit": limit}},
            )
            return
        if event.get("type") == "item.ended" and event.get("agent_id") == "main":
            item = event.get("item") or {}
            if item.get("type") == "system" and item.get("kind") == "compaction":
                session_id = event.get("session_id")
                if not session_id:
                    return
                if item.get("tokens_after") is not None:
                    try:
                        used = max(0, int(item["tokens_after"]))
                    except (TypeError, ValueError):
                        return
                    publish_stream_event(
                        "context",
                        {"sessionId": session_id, "context": {"used": used, "limit": 0}},
                    )
                publish_stream_event(
                    "compaction",
                    {
                        "sessionId": session_id,
                        "status": "completed",
                        "trigger": item.get("trigger") or "manual",
                        "tokensBefore": item.get("tokens_before"),
                        "tokensAfter": item.get("tokens_after"),
                    },
                )
            return
        if event.get("type") == "notice" and event.get("agent_id") == "main":
            if str(event.get("code") or "").startswith("compaction."):
                publish_stream_event(
                    "compaction",
                    {
                        "sessionId": event.get("session_id"),
                        "status": "failed",
                        "message": event.get("detail") or event.get("title") or "Не удалось сжать контекст",
                    },
                )
            return
        if event.get("type") != "interaction":
            return
        session_id = event.get("session_id")
        interaction_id = event.get("interaction_id")
        if not session_id or not interaction_id:
            return
        with self.lock:
            if event.get("status") == "ended":
                self.interactions.pop(session_id, None)
            else:
                self.interactions[session_id] = event

    def interaction(self, session_id):
        with self.lock:
            return self.interactions.get(session_id)

    def clear_interaction(self, session_id):
        with self.lock:
            self.interactions.pop(session_id, None)

    def close(self):
        if self.process and self.process.poll() is None:
            try:
                self.process.stdin.close()
            except OSError:
                pass
            self.process.terminate()


EVENTS = KimiEvents()
KIMI_EVENTS = {KIMI.base_url: EVENTS}
KIMI_EVENTS_LOCK = threading.Lock()


def events_for_client(client):
    with KIMI_EVENTS_LOCK:
        if client.base_url not in KIMI_EVENTS:
            KIMI_EVENTS[client.base_url] = KimiEvents(client)
        return KIMI_EVENTS[client.base_url]


def ensure_session(card_id):
    with SESSION_LOCKS[(current_project()["id"], card_id)]:
        data = read_board()
        card = find_card(data, card_id)
        existing = card["execution"].get("sessionId")
        if existing:
            if not card["execution"].get("apiBaseUrl") or card["execution"]["apiBaseUrl"] == KIMI.base_url:
                EVENTS.subscribe(existing)
            return card

        ensure_kimi()
        workspace = Path(card.get("workspace") or current_project_root()).expanduser()
        if not workspace.is_dir():
            raise ValueError(f"Рабочая директория не существует: {workspace}")
        title = f"{card['id']} — {card['title']}"
        parent_session = None
        client = preferred_kimi()
        if card.get("epicId"):
            parent = ensure_session(card["epicId"])
            client = kimi_for_card(parent)
            parent_session_id = parent["execution"]["sessionId"]
            parent_workspace = Path(parent.get("workspace") or current_project_root()).expanduser().resolve()
            if workspace.resolve() != parent_workspace:
                raise ValueError("Fork задачи должен использовать ту же рабочую директорию, что и эпик")
            parent_session = client.get(f"/api/v1/sessions/{urllib.parse.quote(parent_session_id)}")
            session = client.post(
                f"/api/v1/sessions/{urllib.parse.quote(parent_session_id)}:fork",
                {
                    "title": title,
                    "metadata": {"kanban_card_id": card_id, "kanban_project_id": current_project()["id"], "epic_id": card["epicId"]},
                },
            )
        else:
            session = client.post(
                "/api/v1/sessions",
                {
                    "title": title,
                    "cwd": str(workspace),
                    "agent_config": {"permission_mode": card["execution"].get("permissionMode") or DEFAULT_PERMISSION_MODE},
                    "metadata": {"cwd": str(workspace), "kanban_card_id": card_id, "kanban_project_id": current_project()["id"]},
                },
            )

        session_id = session["id"]

        def apply(target, _):
            execution = target["execution"]
            execution["sessionId"] = session_id
            execution["apiBaseUrl"] = client.base_url
            execution["status"] = "not_started"
            execution["error"] = None
            execution["sessionCreatedAt"] = utcnow()
            if parent_session:
                execution["forkedFrom"] = parent_session["id"]
                execution["forkSourceVersion"] = parent_session.get("updated_at")
                execution["contextSyncedAt"] = utcnow()
                execution["forkCreatedAt"] = utcnow()

        update_card(card_id, apply)
        events_for_client(client).subscribe(session_id)
        if client.base_url == KIMI.base_url and parent_session is None:
            notify_cli_connection(card)
        return find_card(read_board(), card_id)


def session_context(turns):
    context = {"used": 0}
    latest_at = ""
    for turn in turns:
        turn_at = turn.get("ended_at") or turn.get("started_at") or ""
        for step in turn.get("steps", []):
            usage = step.get("usage") or {}
            if not usage:
                continue
            used = sum(
                int(usage.get(field, 0) or 0)
                for field in ("input_other", "input_cache_read", "input_cache_creation")
            )
            step_at = step.get("ended_at") or step.get("started_at") or turn_at
            if step_at >= latest_at:
                context = {"used": used}
                latest_at = step_at
        for item in turn.get("items", []):
            if item.get("type") != "system" or item.get("kind") != "compaction":
                continue
            if item.get("tokens_after") is None:
                continue
            item_at = item.get("created_at") or turn_at
            if item_at >= latest_at:
                context = {"used": max(0, int(item["tokens_after"]))}
                latest_at = item_at
    return context


def session_conversation_page(session_id, page_size=100, before_ordinal=None, client=None):
    client = client or KIMI
    query = f"page_size={page_size}"
    if before_ordinal is not None:
        query += f"&before_ordinal={before_ordinal}"
    result = client.get(
        f"/api/v1/sessions/{urllib.parse.quote(session_id)}/agents/main/turns?{query}"
    )
    turns = result.get("turns", [])
    messages = []
    for turn in turns:
        for item in turn.get("items", []):
            item_type = item.get("type")
            if item_type not in ("user_message", "assistant_message"):
                continue
            text = item.get("text", "")
            if not text:
                continue
            messages.append(
                {
                    "id": item.get("item_id"),
                    "role": "user" if item_type == "user_message" else "assistant",
                    "content": [{"type": "text", "text": text}],
                    "created_at": item.get("created_at") or turn.get("started_at", ""),
                    "turn_ordinal": turn.get("ordinal"),
                }
            )
    ordinals = [turn["ordinal"] for turn in turns if isinstance(turn.get("ordinal"), int)]
    next_before_ordinal = min(ordinals) if ordinals else None
    return {
        "messages": messages,
        "context": session_context(turns),
        "hasMore": bool(result.get("has_more") and next_before_ordinal is not None),
        "nextBeforeOrdinal": next_before_ordinal,
    }


def session_conversation(session_id, page_size=100, client=None):
    page = session_conversation_page(session_id, page_size=page_size, client=client)
    return page["messages"], page["context"]


def session_queued_messages(session_id, client=None):
    client = client or KIMI
    result = client.get(f"/api/v1/sessions/{urllib.parse.quote(session_id)}/prompts")
    messages = []
    for position, prompt in enumerate(result.get("queued", []), start=1):
        messages.append(
            {
                "id": prompt.get("user_message_id") or prompt.get("prompt_id"),
                "role": "user",
                "content": prompt.get("content") or [],
                "created_at": prompt.get("created_at") or "",
                "status": "queued",
                "queue_position": position,
            }
        )
    return messages


def session_messages(session_id, page_size=100, client=None):
    messages, _ = session_conversation(session_id, page_size=page_size, client=client)
    return messages


def session_turn_error(session_id, client=None):
    client = client or KIMI
    result = client.get(
        f"/api/v1/sessions/{urllib.parse.quote(session_id)}/agents/main/turns?page_size=10"
    )
    for turn in reversed(result.get("turns", [])):
        if turn.get("error"):
            return turn["error"], turn
    return {}, {}


def session_interaction(session, client=None):
    client = client or KIMI
    if session.get("pending_interaction", "none") == "none":
        return None
    session_id = session["id"]
    result = client.get(f"/api/v1/sessions/{urllib.parse.quote(session_id)}/interactions")
    items = result.get("items", [])
    return items[0] if items else None


def message_text(message):
    parts = message.get("content") or []
    if isinstance(parts, str):
        return parts
    return "\n".join(
        part.get("text", "")
        for part in parts
        if isinstance(part, dict) and part.get("type") == "text" and part.get("text")
    ).strip()


def refresh_card(card_id):
    data = read_board()
    card = find_card(data, card_id)
    session_id = card["execution"].get("sessionId")
    if not session_id:
        return card, None
    client = kimi_for_card(card)
    session = client.get(f"/api/v1/sessions/{urllib.parse.quote(session_id)}")
    execution = card["execution"]
    status = execution.get("status", "not_started")
    new_status = status
    new_column = card["column"]
    error = execution.get("error")
    error_details = execution.get("errorDetails")
    failed_at = execution.get("failedAt")
    last_prompt = execution.get("lastPrompt", "")
    session_updated_at = session.get("updated_at") or ""

    if session.get("pending_interaction", "none") != "none":
        new_status = "attention"
        if new_column not in ("На паузе", "Готово"):
            new_column = "Требуется действие"
    elif session.get("activity", "idle") != "idle":
        new_status = "running"
        if new_column in ("Черновик", "Готово к запуску", "Требуется действие"):
            new_column = "Выполняется"
    elif session.get("last_turn_outcome") == "failed" or status == "failed":
        new_status = "failed"
        new_column = "Заблокировано"
        if not error_details or not failed_at:
            turn_error, turn = session_turn_error(session_id, client=client)
            error_details = turn_error or error_details or {"message": "Агент завершил работу с ошибкой"}
            failed_at = turn.get("ended_at") or utcnow()
        error = error_details.get("message") or "Агент завершил работу с ошибкой"
        last_prompt = session.get("last_prompt") or last_prompt
    elif status in ("running", "attention"):
        reason = session.get("last_turn_outcome")
        if reason == "completed":
            new_status = "completed"
            new_column = "На проверке"
        elif reason == "cancelled":
            new_status = "cancelled"
        else:
            new_status = "completed"
            new_column = "На проверке"

    if new_status in ("running", "attention", "completed"):
        error = None
        error_details = None
        failed_at = None

    summary = execution.get("resultSummary", "")
    completed_at = execution.get("completedAt")
    if new_status == "completed" and status != "completed":
        messages = session_messages(session_id, page_size=30, client=client)
        latest = next(
            (message_text(item) for item in reversed(messages) if item.get("role") == "assistant" and message_text(item)),
            "",
        )
        if latest:
            summary = latest[:12000]
        completed_at = utcnow()

    if (
        new_status != status
        or new_column != card["column"]
        or summary != execution.get("resultSummary", "")
        or error != execution.get("error")
        or error_details != execution.get("errorDetails")
        or failed_at != execution.get("failedAt")
        or last_prompt != execution.get("lastPrompt", "")
        or completed_at != execution.get("completedAt")
        or session_updated_at != execution.get("lastSessionUpdatedAt", "")
    ):
        def apply(target, _):
            target["column"] = new_column
            target["execution"].update(
                {
                    "status": new_status,
                    "resultSummary": summary,
                    "error": error,
                    "errorDetails": error_details,
                    "failedAt": failed_at,
                    "lastPrompt": last_prompt,
                    "completedAt": completed_at,
                    "lastSessionUpdatedAt": session_updated_at,
                    "lastSeenAt": utcnow(),
                }
            )

        card = update_card(card_id, apply)
    return card, session


def compact_context(card_id, instruction=""):
    if not isinstance(instruction, str):
        raise ValueError("Инструкция для сжатия должна быть строкой")
    card = ensure_session(card_id)
    session_id = card["execution"]["sessionId"]
    client = kimi_for_card(card)
    result = client.post(
        f"/api/v1/sessions/{urllib.parse.quote(session_id)}:compact",
        {"instruction": instruction.strip()},
        timeout=90,
    )
    events_for_client(client).subscribe(session_id)
    return {"result": result, "card": card}


def submit_prompt(card_id, text, files=None, permission_mode="", model="", plan_mode=False, skills=None, acceptance_stage=""):
    files = files or []
    skills = skills or []
    if not text.strip() and not files and not skills:
        raise ValueError("Введите запрос или прикрепите файл")
    card = ensure_session(card_id)
    permission_mode = permission_mode or card["execution"].get("permissionMode") or DEFAULT_PERMISSION_MODE
    client = kimi_for_card(card)
    model = model.strip() or card["execution"].get("model") or DEFAULT_MODEL
    if model:
        available_models = client.get("/api/v1/models").get("items", [])
        if model not in {item.get("model") for item in available_models}:
            raise ValueError("Выбранная модель недоступна в Kimi Code")
    if skills:
        available_skills = client.get(
            f"/api/v1/sessions/{urllib.parse.quote(card['execution']['sessionId'])}/skills"
        ).get("skills", [])
        validated_skills = []
        for skill in skills:
            match = next(
                (
                    item for item in available_skills
                    if item.get("name") == skill.get("name")
                    and (not skill.get("path") or item.get("path") == skill.get("path"))
                ),
                None,
            )
            if not match:
                raise ValueError(f"Skill недоступен в текущей сессии: {skill.get('name')}")
            validated_skills.append(
                {
                    "name": match["name"],
                    "path": match.get("path"),
                    "args": str(skill.get("args") or ""),
                }
            )
        skills = validated_skills
    session_id = card["execution"]["sessionId"]
    uploaded = [client.upload(item["name"], item["content"], item["media_type"]) for item in files]
    content = []
    if text.strip():
        content.append({"type": "text", "text": text.strip()})
    for item in uploaded:
        media_type = item.get("media_type") or "application/octet-stream"
        if media_type.startswith("image/"):
            content.append({"type": "image", "source": {"kind": "file", "file_id": item["id"]}})
        elif media_type.startswith("video/"):
            content.append({"type": "video", "source": {"kind": "file", "file_id": item["id"]}})
        else:
            content.append(
                {
                    "type": "file",
                    "file_id": item["id"],
                    "name": item.get("name") or "file",
                    "media_type": media_type,
                    "size": item.get("size") or 0,
                }
            )

    if not content and skills:
        content.append({"type": "text", "text": ""})

    prompt_id = f"kanban-{uuid.uuid4().hex}"
    started_at = utcnow()

    def before(target, _):
        target["execution"].update(
            {
                "status": "running",
                "error": None,
                "errorDetails": None,
                "failedAt": None,
                "lastPrompt": text.strip(),
                "permissionMode": permission_mode,
                "planMode": bool(plan_mode),
                "startedAt": started_at,
                "completedAt": None,
                "promptId": prompt_id,
                "model": model,
            }
        )
        if acceptance_stage:
            target["execution"]["acceptanceStage"] = acceptance_stage
        if target["column"] not in ("На паузе", "Готово"):
            target["column"] = "Выполняется"
        for item in uploaded:
            target["attachments"].append(
                {
                    "fileId": item["id"],
                    "name": item.get("name"),
                    "mediaType": item.get("media_type"),
                    "size": item.get("size"),
                    "createdAt": item.get("created_at") or started_at,
                    "promptId": prompt_id,
                }
            )

    update_card(card_id, before)
    payload = {"content": content, "prompt_id": prompt_id, "permission_mode": permission_mode}
    if model:
        payload["model"] = model
    if plan_mode:
        payload["plan_mode"] = True
    if skills:
        payload["skills"] = skills
    try:
        prompt = client.post(
            f"/api/v1/sessions/{urllib.parse.quote(session_id)}/prompts", payload, timeout=90
        )
    except Exception as error:
        def failed(target, _):
            target["execution"].update(
                {
                    "status": "failed",
                    "error": str(error),
                    "errorDetails": {"message": str(error), "stage": "submit"},
                    "failedAt": utcnow(),
                }
            )

        update_card(card_id, failed)
        raise
    events_for_client(client).subscribe(session_id)
    return {"prompt": prompt, "card": find_card(read_board(), card_id)}


def parse_multipart(content_type, body):
    message = BytesParser(policy=default).parsebytes(
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("ascii") + body
    )
    if not message.is_multipart():
        raise ValueError("Ожидался multipart/form-data")
    fields = {}
    files = []
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        payload = part.get_payload(decode=True) or b""
        filename = part.get_filename()
        if filename:
            files.append(
                {
                    "name": Path(filename).name,
                    "content": payload,
                    "media_type": part.get_content_type(),
                }
            )
        elif name:
            fields[name] = payload.decode(part.get_content_charset() or "utf-8")
    return fields, files


class KanbanHandler(BaseHTTPRequestHandler):
    server_version = "SmartComKanban/2.0"
    protocol_version = "HTTP/1.1"

    def log_request(self, code="-", size="-"):
        if int(code) >= 400:
            super().log_request(code, size)

    def send_bytes(self, status, content, content_type, filename=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        if filename:
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{urllib.parse.quote(filename)}")
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, status, data):
        content = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_bytes(200 if status == 200 else status, content, "application/json; charset=utf-8")

    def read_body(self, limit=MAX_JSON_SIZE):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > limit:
            raise ValueError("Некорректный или слишком большой размер данных")
        return self.rfile.read(length)

    def read_json(self):
        return json.loads(self.read_body().decode("utf-8"))

    def stream_events(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        self.wfile.write(b"retry: 3000\n\n")
        self.write_stream_event("notifications", unread_notifications())
        self.wfile.flush()
        with STREAM_CONDITION:
            last_sequence = STREAM_SEQUENCE
        try:
            while True:
                with STREAM_CONDITION:
                    pending = [item for item in STREAM_EVENTS if item[0] > last_sequence]
                    if not pending:
                        STREAM_CONDITION.wait(timeout=25)
                        pending = [item for item in STREAM_EVENTS if item[0] > last_sequence]
                if not pending:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                    continue
                for sequence, event_type, payload in pending:
                    last_sequence = sequence
                    if event_type in ("card", "cardRemoved") and payload.get("projectId") != current_project()["id"]:
                        continue
                    self.write_stream_event(event_type, payload, sequence)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.close_connection = True

    def write_stream_event(self, event_type, payload, sequence=None):
        if sequence is not None:
            self.wfile.write(f"id: {sequence}\n".encode("ascii"))
        self.wfile.write(f"event: {event_type}\n".encode("utf-8"))
        content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.wfile.write(b"data: " + content + b"\n\n")

    def do_GET(self):
        self.run(self.route_get)

    def do_POST(self):
        self.run(self.route_post)

    def do_PUT(self):
        self.run(self.route_put)

    def run(self, route):
        try:
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            select_project(query.get("project", [DEFAULT_PROJECT_ID])[0])
            route()
        except NotFoundError as error:
            self.send_json(404, {"error": str(error)})
        except ConflictError as error:
            self.send_json(409, {"error": str(error)})
        except KimiError as error:
            self.send_json(502, {"error": str(error)})
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as error:
            self.send_json(400, {"error": str(error)})
        except OSError as error:
            self.send_json(500, {"error": f"Ошибка файловой операции: {error}"})
        except Exception as error:
            self.send_json(500, {"error": f"Внутренняя ошибка: {error}"})
        finally:
            PROJECT_CONTEXT.value = None

    def route_get(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/files/plantuml":
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            self.send_json(200, read_plantuml_file(query.get("path", [""])[0]))
        elif path == "/api/files/markdown":
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            self.send_json(200, read_markdown_file(query.get("path", [""])[0]))
        elif path == "/api/events":
            self.stream_events()
        elif path == "/api/notifications":
            self.send_json(200, unread_notifications())
        elif path == "/api/project/mcp":
            self.send_json(200, {"items": list_project_mcp(), "project": current_project()["id"]})
        elif path == "/api/project/skills":
            self.send_json(200, {"items": list_project_skills(), "project": current_project()["id"]})
        elif path == "/api/projects":
            self.send_json(200, {"items": load_projects(), "defaultProjectId": DEFAULT_PROJECT_ID})
        elif path == "/api/kanban":
            self.send_json(200, read_board())
        elif path == "/api/kimi/health":
            self.send_json(
                200,
                {
                    "available": kimi_available(),
                    "cliInstalled": bool(shutil.which("kimi")),
                    "requiresAuthentication": not KIMI.token_path.exists(),
                },
            )
        elif path == "/api/kimi/models":
            ensure_kimi()
            self.send_json(200, preferred_kimi().get("/api/v1/models"))
        elif path == "/api/kimi/usage":
            ensure_kimi()
            self.send_json(200, preferred_kimi().get("/api/v1/oauth/usage"))
        elif path in ("/", "/kanban.html"):
            self.send_bytes(200, PAGE_FILE.read_bytes(), "text/html; charset=utf-8")
        elif path == "/kanban.css":
            self.send_bytes(200, CSS_FILE.read_bytes(), "text/css; charset=utf-8")
        elif path == "/kanban.js":
            self.send_bytes(200, JS_FILE.read_bytes(), "text/javascript; charset=utf-8")
        elif path in ("/favicon.ico", "/assets/favicon.png"):
            self.send_bytes(200, (ROOT / "assets" / "favicon.png").read_bytes(), "image/png")
        else:
            match = re.fullmatch(r"/api/cards/([^/]+)/skills", path)
            if match:
                ensure_kimi()
                card = find_card(read_board(), urllib.parse.unquote(match.group(1)))
                session_id = card["execution"].get("sessionId")
                if not session_id:
                    raise ValueError("Сессия ещё не создана")
                client = kimi_for_card(card)
                result = client.get(f"/api/v1/sessions/{urllib.parse.quote(session_id)}/skills")
                self.send_json(200, result)
                return
            match = re.fullmatch(r"/api/cards/([^/]+)/messages", path)
            if match:
                query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                try:
                    page_size = int(query.get("page_size", ["30"])[0])
                    before_ordinal = int(query["before_ordinal"][0]) if "before_ordinal" in query else None
                except ValueError as error:
                    raise ValueError("Параметры истории должны быть целыми числами") from error
                if not 1 <= page_size <= 200 or before_ordinal is not None and before_ordinal < 0:
                    raise ValueError("Некорректные параметры истории")
                card_id = urllib.parse.unquote(match.group(1))
                card, session = refresh_card(card_id)
                session_id = card["execution"].get("sessionId")
                page = {"messages": [], "context": {"used": 0}, "hasMore": False, "nextBeforeOrdinal": None}
                client = kimi_for_card(card)
                if session_id:
                    page = session_conversation_page(
                        session_id,
                        page_size=page_size,
                        before_ordinal=before_ordinal,
                        client=client,
                    )
                    if before_ordinal is None:
                        page["messages"].extend(session_queued_messages(session_id, client=client))
                    events_for_client(client).subscribe(session_id)
                self.send_json(
                    200,
                    {
                        "card": card,
                        "session": session,
                        "messages": page["messages"],
                        "context": page["context"],
                        "hasMore": page["hasMore"],
                        "nextBeforeOrdinal": page["nextBeforeOrdinal"],
                        "interaction": session_interaction(session, client=client) if session else None,
                    },
                )
                return
            match = re.fullmatch(r"/api/cards/([^/]+)/status", path)
            if match:
                card, session = refresh_card(urllib.parse.unquote(match.group(1)))
                session_id = card["execution"].get("sessionId")
                self.send_json(
                    200,
                    {"card": card, "session": session, "interaction": session_interaction(session, client=kimi_for_card(card)) if session else None},
                )
                return
            match = re.fullmatch(r"/api/cards/([^/]+)/attachments/([^/]+)", path)
            if match:
                ensure_kimi()
                file_id = urllib.parse.unquote(match.group(2))
                card = find_card(read_board(), urllib.parse.unquote(match.group(1)))
                content = kimi_for_card(card).get(f"/api/v1/files/{urllib.parse.quote(file_id)}")
                attachment = next(
                    (item for item in card["attachments"] if item.get("fileId") == file_id), None
                )
                if not attachment:
                    raise NotFoundError("Вложение не принадлежит карточке")
                self.send_bytes(
                    200,
                    content,
                    attachment.get("mediaType") or "application/octet-stream",
                    attachment.get("name"),
                )
                return
            raise NotFoundError("Страница не найдена")

    def route_put(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/project/workspaces":
            self.send_json(200, update_project_workspaces(self.read_json()))
            return
        if path != "/api/kanban":
            raise NotFoundError("Страница не найдена")
        data = self.read_json()
        expected_revision = data.get("revision")
        previous_cards = {card["id"]: card for card in read_board()["cards"]}
        result = write_board(data, expected_revision=expected_revision)
        for card in result["cards"]:
            previous = previous_cards.get(card["id"])
            if previous:
                notify_card_change(current_project()["id"], notification_card_snapshot(previous), card)
            if previous != card:
                publish_stream_event("card", {"projectId": current_project()["id"], "card": card})
        for card_id in previous_cards.keys() - {card["id"] for card in result["cards"]}:
            publish_stream_event("cardRemoved", {"projectId": current_project()["id"], "cardId": card_id})
        self.send_json(200, result)

    def route_post(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/system/select-path":
            self.send_json(200, select_path(self.read_json()))
            return
        if path == "/api/notifications/read":
            self.send_json(200, mark_notifications_read(self.read_json()))
            return
        if path == "/api/files/plantuml":
            self.send_json(200, write_plantuml_file(self.read_json()))
            return
        if path == "/api/files/markdown":
            self.send_json(200, write_markdown_file(self.read_json()))
            return
        if path == "/api/plantuml/render":
            self.send_json(200, render_plantuml(self.read_json()))
            return
        if path == "/api/project/mcp/test":
            self.send_json(200, test_project_mcp(self.read_json()))
            return
        if path == "/api/project/mcp":
            self.send_json(200, update_project_mcp(self.read_json()))
            return
        if path == "/api/project/skills":
            self.send_json(200, add_project_skill(self.read_json()))
            return
        if path == "/api/projects":
            result = register_project(self.read_json())
            self.send_json(200, result)
            return
        if path == "/api/kimi/start":
            ensure_kimi()
            self.send_json(200, {"available": True})
            return
        match = re.fullmatch(r"/api/cards/([^/]+)/session", path)
        if match:
            card = ensure_session(urllib.parse.unquote(match.group(1)))
            self.send_json(200, {"card": card})
            return
        match = re.fullmatch(r"/api/cards/([^/]+)/prompt", path)
        if match:
            fields, files = parse_multipart(self.headers.get("Content-Type", ""), self.read_body(MAX_UPLOAD_SIZE))
            permission_mode = fields.get("permissionMode", DEFAULT_PERMISSION_MODE)
            if permission_mode not in ("manual", "yolo", "auto"):
                raise ValueError("Некорректный режим разрешений")
            skills = json.loads(fields.get("skills", "[]"))
            if not isinstance(skills, list):
                raise ValueError("Skills должны быть списком")
            result = submit_prompt(
                urllib.parse.unquote(match.group(1)),
                fields.get("text", ""),
                files,
                permission_mode,
                fields.get("model", ""),
                fields.get("planMode", "").lower() == "true",
                skills,
                fields.get("acceptanceStage", ""),
            )
            self.send_json(200, result)
            return
        match = re.fullmatch(r"/api/cards/([^/]+)/compact", path)
        if match:
            payload = self.read_json()
            result = compact_context(
                urllib.parse.unquote(match.group(1)),
                payload.get("instruction", ""),
            )
            self.send_json(200, result)
            return
        match = re.fullmatch(r"/api/cards/([^/]+)/permission", path)
        if match:
            card_id = urllib.parse.unquote(match.group(1))
            payload = self.read_json()
            permission_mode = payload.get("permissionMode", DEFAULT_PERMISSION_MODE)
            if permission_mode not in ("manual", "yolo", "auto"):
                raise ValueError("Некорректный режим разрешений")
            card = find_card(read_board(), card_id)
            session_id = card["execution"].get("sessionId")
            if not session_id:
                raise ValueError("Сессия ещё не создана")
            result = kimi_for_card(card).post(
                f"/api/v1/sessions/{urllib.parse.quote(session_id)}/profile",
                {"agent_config": {"permission_mode": permission_mode}},
            )
            card = update_card(
                card_id,
                lambda target, _: target["execution"].update({"permissionMode": permission_mode}),
            )
            self.send_json(200, {"card": card, "result": result})
            return
        match = re.fullmatch(r"/api/cards/([^/]+)/(abort|sync|collect|recreate)", path)
        if match:
            card_id = urllib.parse.unquote(match.group(1))
            action = match.group(2)
            if action == "abort":
                card = find_card(read_board(), card_id)
                session_id = card["execution"].get("sessionId")
                if not session_id:
                    raise ValueError("Сессия ещё не создана")
                result = kimi_for_card(card).post(f"/api/v1/sessions/{urllib.parse.quote(session_id)}:cancel")
                card = update_card(card_id, lambda target, _: target["execution"].update({"status": "cancelled"}))
                self.send_json(200, {"card": card, "result": result})
            elif action == "sync":
                result = self.sync_epic(card_id)
                self.send_json(200, result)
            elif action == "collect":
                result = self.collect_epic(card_id)
                self.send_json(200, result)
            else:
                result = self.recreate_fork(card_id)
                self.send_json(200, result)
            return
        match = re.fullmatch(r"/api/cards/([^/]+)/interactions/([^/]+)", path)
        if match:
            card_id = urllib.parse.unquote(match.group(1))
            interaction_id = urllib.parse.unquote(match.group(2))
            card = find_card(read_board(), card_id)
            session_id = card["execution"].get("sessionId")
            if not session_id:
                raise ValueError("Сессия ещё не создана")
            client = kimi_for_card(card)
            result = client.post(
                f"/api/v1/sessions/{urllib.parse.quote(session_id)}/interactions/{urllib.parse.quote(interaction_id)}",
                self.read_json(),
            )
            events_for_client(client).clear_interaction(session_id)
            self.send_json(200, {"result": result, "card": card})
            return
        raise NotFoundError("Страница не найдена")

    def sync_epic(self, card_id):
        data = read_board()
        card = find_card(data, card_id)
        if not card.get("epicId"):
            raise ValueError("Синхронизация доступна только задаче эпика")
        parent = ensure_session(card["epicId"])
        parent_id = parent["execution"]["sessionId"]
        last_sync = card["execution"].get("contextSyncedAt")
        messages = session_messages(parent_id, client=kimi_for_card(parent))
        changes = []
        for message in messages:
            created_at = message.get("created_at", "")
            text = message_text(message)
            if text and (not last_sync or created_at > last_sync):
                changes.append((created_at, message.get("role", "unknown"), text))
        if not changes:
            raise ValueError("В эпике нет новых текстовых изменений")
        text = "Новый контекст эпика. Учти эти изменения в текущей задаче:\n\n" + "\n\n".join(
            f"[{role}]\n{change}" for _, role, change in changes
        )
        result = submit_prompt(card_id, text)
        latest = max(item[0] for item in changes)
        update_card(card_id, lambda target, _: target["execution"].update({"contextSyncedAt": latest}))
        return result

    def collect_epic(self, card_id):
        data = read_board()
        epic = find_card(data, card_id)
        if epic["kind"] != "epic":
            raise ValueError("Сбор итога доступен только эпику")
        children = [card for card in data["cards"] if card.get("epicId") == card_id]
        if not children:
            raise ValueError("В эпике пока нет задач")
        lines = []
        for child in children:
            summary = child["execution"].get("resultSummary") or "Результат ещё не получен"
            lines.append(f"{child['id']} — {child['title']}\nСтатус: {child['column']}\nРезультат: {summary}")
        text = (
            "Собери итог эпика по результатам дочерних задач. Выдели выполненное, риски и оставшиеся действия.\n\n"
            + "\n\n".join(lines)
        )
        return submit_prompt(card_id, text)

    def recreate_fork(self, card_id):
        data = read_board()
        card = find_card(data, card_id)
        if not card.get("epicId"):
            raise ValueError("Пересоздать fork можно только у задачи эпика")
        session_id = card["execution"].get("sessionId")
        if session_id:
            session = kimi_for_card(card).get(f"/api/v1/sessions/{urllib.parse.quote(session_id)}")
            if session.get("activity", "idle") != "idle":
                raise ConflictError("Сначала остановите текущее выполнение")

        def reset(target, _):
            previous = target["execution"].copy()
            if previous.get("sessionId"):
                target["previousSessions"].append(previous)
            target["execution"] = {
                "sessionId": None,
                "status": "not_started",
                "resultSummary": "",
                "error": None,
            }

        update_card(card_id, reset)
        card = ensure_session(card_id)
        return {"card": card}


class KanbanServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True


def main():
    parser = argparse.ArgumentParser(description="Локальная канбан-доска SmartCom с агентами Kimi Code")
    parser.add_argument("--port", type=int, default=8765, help="Начальный порт сервера (по умолчанию 8765)")
    parser.add_argument("--open", action="store_true", help="Открыть доску в браузере")
    args = parser.parse_args()

    server = None
    for port in range(args.port, args.port + 100):
        try:
            server = KanbanServer(("127.0.0.1", port), KanbanHandler)
            break
        except OSError:
            continue
    if server is None:
        raise RuntimeError("Не найден свободный порт для канбан-доски")
    threading.Thread(target=monitor_agent_sessions, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        for events in KIMI_EVENTS.values():
            events.close()
        if KIMI_PROCESS and KIMI_PROCESS.poll() is None:
            KIMI_PROCESS.terminate()
        server.server_close()


if __name__ == "__main__":
    main()
