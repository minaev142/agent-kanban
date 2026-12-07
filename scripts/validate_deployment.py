#!/usr/bin/env python3
"""Run isolated contract checks against a deployment without touching its live data."""

import argparse
import copy
import importlib.util
import json
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from http.client import HTTPConnection
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
from mock_kimi_server import MockKimiServer

REQUIRED = [
    "kanban_server.py", "kimi_client.py", "kimi_ws_bridge.cjs",
    "kanban.html", "kanban.css", "kanban.js", "start_kanban.cmd",
    "start_kanban.sh", "kanban_tray.ps1", "kanban_tray.vbs", "kanban.json",
    "kanban_projects.json", "kanban_notifications.json", "open_kanban.url",
    "assets/favicon.png", "assets/favicon.ico", "vendor/plantuml.jar",
]


class Results:
    def __init__(self):
        self.passed = 0
        self.skipped = 0

    def section(self, name):
        print(f"\n== {name}")

    def expect(self, condition, name, details=""):
        if not condition:
            raise AssertionError(f"{name}: {details}")
        self.passed += 1
        print(f"PASS {name}")

    def skip(self, name, reason):
        self.skipped += 1
        print(f"SKIP {name}: {reason}")


class BoardClient:
    def __init__(self, port):
        self.port = port

    def request(self, method, path, payload=None, body=None, headers=None, timeout=45):
        connection = HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        request_headers = dict(headers or {})
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            request_headers["Content-Type"] = "application/json"
        connection.request(method, path, body=body, headers=request_headers)
        response = connection.getresponse()
        content = response.read()
        content_type = response.getheader("Content-Type", "")
        status = response.status
        connection.close()
        if "application/json" in content_type:
            return status, json.loads(content.decode("utf-8"))
        return status, content

    def get(self, path):
        return self.request("GET", path)

    def post(self, path, payload=None, **kwargs):
        return self.request("POST", path, payload=payload, **kwargs)

    def put(self, path, payload):
        return self.request("PUT", path, payload=payload)


def multipart(fields, files=None):
    boundary = "----KanbanValidationBoundary"
    chunks = []
    for name, value in fields.items():
        chunks.extend([
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n".encode(),
            str(value).encode("utf-8"),
            b"\r\n",
        ])
    for name, filename, media_type, content in files or []:
        chunks.extend([
            (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; "
                f"filename=\"{filename}\"\r\nContent-Type: {media_type}\r\n\r\n"
            ).encode(),
            content,
            b"\r\n",
        ])
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), {"Content-Type": f"multipart/form-data; boundary={boundary}"}


def read_sse_headers(response):
    events = []
    current = {}
    while True:
        line = response.fp.readline()
        if not line:
            raise AssertionError("SSE closed unexpectedly")
        text = line.decode("utf-8").rstrip("\r\n")
        if text == "":
            if current:
                events.append(current)
                return events
            continue
        if text.startswith(":") or text.startswith("retry:"):
            continue
        key, _, value = text.partition(":")
        current[key] = value.lstrip()


def read_sse_until(response, event_type, limit=30):
    current = {}
    for _ in range(limit):
        line = response.fp.readline()
        if not line:
            raise AssertionError("SSE closed before expected event")
        text = line.decode("utf-8").rstrip("\r\n")
        if not text:
            if current.get("event") == event_type:
                return current
            current = {}
            continue
        if text.startswith(":"):
            continue
        key, _, value = text.partition(":")
        current[key] = value.lstrip()
    raise AssertionError(f"SSE event {event_type} not received")


def copy_runtime(target, destination):
    destination.mkdir()
    for relative in REQUIRED:
        source = target / relative
        target_path = destination / relative
        target_path.parent.mkdir(parents=True, exist_ok=True)
        if relative in {"kanban.json", "kanban_projects.json", "kanban_notifications.json"}:
            continue
        shutil.copy2(source, target_path)


def prepare_temp_install(target, temp_root):
    work = temp_root / "app"
    copy_runtime(target, work)
    board = {
        "project": "Validation",
        "updated": "2026-12-07",
        "note": "",
        "columns": [
            "Выполняется", "На паузе", "Готово", "Черновик",
            "Готово к запуску", "Требуется действие", "На проверке", "Заблокировано",
        ],
        "cards": [], "groups": [], "revision": 0,
    }
    (work / "kanban.json").write_text(json.dumps(board, ensure_ascii=False), encoding="utf-8")
    (work / "kanban_notifications.json").write_text("[]\n", encoding="utf-8")
    registry = [{
        "id": "smartcom", "name": "Validation", "root": str(work),
        "dataFile": str(work / "kanban.json"), "workspaces": [str(work)],
    }]
    (work / "kanban_projects.json").write_text(json.dumps(registry, ensure_ascii=False), encoding="utf-8")
    return work


def load_server(work, mock, home):
    os.environ["KIMI_CODE_HOME"] = str(home)
    home.mkdir(parents=True, exist_ok=True)
    (home / "server.token").write_text("test-token\n", encoding="utf-8")
    sys.path.insert(0, str(work))
    try:
        spec = importlib.util.spec_from_file_location("kanban_under_validation", work / "kanban_server.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path.pop(0)
    from kimi_client import KimiClient
    client = KimiClient(mock.base_url)
    module.KIMI = client
    module.KIMI_CLIENTS = {client.base_url: client}

    class FakeEvents:
        def __init__(self):
            self.subscriptions = set()
            self.interactions = {}

        def subscribe(self, session_id):
            self.subscriptions.add(session_id)

        def interaction(self, session_id):
            return self.interactions.get(session_id)

        def clear_interaction(self, session_id):
            self.interactions.pop(session_id, None)

        def close(self):
            pass

    fake = FakeEvents()
    module.EVENTS = fake
    module.KIMI_EVENTS = {client.base_url: fake}
    return module, client


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True)
    parser.add_argument("--keep-temp", action="store_true")
    parser.add_argument("--skip-plantuml", action="store_true")
    args = parser.parse_args()
    target = Path(args.target).expanduser().resolve()
    results = Results()
    missing = [name for name in REQUIRED if not (target / name).is_file()]
    if missing:
        raise SystemExit(f"Deployment is incomplete: {', '.join(missing)}")

    results.section("Static validation")
    for name in ("kanban.json", "kanban_projects.json", "kanban_notifications.json"):
        json.loads((target / name).read_text(encoding="utf-8"))
    results.expect(True, "deployment JSON parses")
    registry = json.loads((target / "kanban_projects.json").read_text(encoding="utf-8"))
    results.expect(isinstance(registry, list) and bool(registry), "project registry is nonempty")

    temp_root = Path(tempfile.mkdtemp(prefix="kimi-kanban-validation-"))
    mock = MockKimiServer()
    mock_thread = threading.Thread(target=mock.serve_forever, daemon=True)
    mock_thread.start()
    board_server = None
    board_thread = None
    exit_code = 0
    try:
        work = prepare_temp_install(target, temp_root)
        py_compile.compile(str(work / "kanban_server.py"), cfile=str(temp_root / "kanban_server.pyc"), doraise=True)
        py_compile.compile(str(work / "kimi_client.py"), cfile=str(temp_root / "kimi_client.pyc"), doraise=True)
        results.expect(True, "Python sources compile")
        if shutil.which("node"):
            subprocess.run(["node", "--check", str(work / "kimi_ws_bridge.cjs")], check=True, capture_output=True)
            result = subprocess.run(["node", "--check", str(work / "kanban.js")], check=True, capture_output=True)
            results.expect(result.returncode == 0, "JavaScript and WebSocket bridge parse")
        else:
            results.skip("JavaScript syntax", "node not found")
        if shutil.which("sh"):
            subprocess.run(["sh", "-n", str(work / "start_kanban.sh")], check=True, capture_output=True)
            results.expect(True, "Unix launcher parses")
        else:
            results.skip("Unix launcher syntax", "sh not found")

        module, kimi_client = load_server(work, mock, temp_root / "kimi-home")
        board_server = module.KanbanServer(("127.0.0.1", 0), module.KanbanHandler)
        board_thread = threading.Thread(target=board_server.serve_forever, daemon=True)
        board_thread.start()
        client = BoardClient(board_server.server_address[1])

        results.section("Static files, board schema and revisions")
        status, content = client.get("/")
        results.expect(status == 200 and b"agent-dialog" in content, "HTML served")
        status, content = client.get("/kanban.css")
        results.expect(status == 200 and b"--accent: #2563eb" in content, "normative CSS served")
        status, projects = client.get("/api/projects")
        results.expect(status == 200 and projects["defaultProjectId"] == "smartcom", "project list")
        status, missing_project = client.get("/api/kanban?project=unknown")
        results.expect(status == 404 and "error" in missing_project, "unknown project rejected")
        status, initial = client.get("/api/kanban?project=smartcom")
        results.expect(status == 200 and initial["revision"] == 0 and len(initial["columns"]) == 8, "clean board schema")

        initial["cards"] = [
            {"kind": "epic", "title": "Эпик", "column": "Черновик", "workspace": str(work)},
            {"kind": "task", "title": "Задача", "column": "Черновик", "workspace": str(work), "epicId": "EPIC-1", "acceptanceCriteria": ["работает"]},
        ]
        status, saved = client.put("/api/kanban?project=smartcom", initial)
        results.expect(status == 200 and saved["revision"] == 1, "create cards")
        results.expect(saved["cards"][0]["id"] == "EPIC-1" and saved["cards"][1]["id"] == "KAN-1", "automatic IDs")
        results.expect(saved["cards"][1]["execution"]["model"] == "kimi-code/k3.1-pro", "execution defaults")
        stale = copy.deepcopy(saved)
        stale["revision"] = 0
        stale["cards"] = []
        status, conflict = client.put("/api/kanban?project=smartcom", stale)
        results.expect(status == 409, "stale revision returns 409")

        sse_connection = HTTPConnection("127.0.0.1", board_server.server_address[1], timeout=10)
        sse_connection.request("GET", "/api/events?project=smartcom")
        sse_response = sse_connection.getresponse()
        first_events = read_sse_headers(sse_response)
        results.expect(first_events[0]["event"] == "notifications", "SSE initial notification snapshot")
        changed = copy.deepcopy(saved)
        changed["cards"][1]["column"] = "Готово к запуску"
        status, saved = client.put("/api/kanban?project=smartcom", changed)
        card_event = read_sse_until(sse_response, "card")
        card_payload = json.loads(card_event["data"])
        results.expect(card_payload["card"]["id"] == "KAN-1", "SSE card update")
        sse_connection.close()

        invalid = copy.deepcopy(saved)
        invalid["cards"][1]["epicId"] = "KAN-1"
        status, _ = client.put("/api/kanban?project=smartcom", invalid)
        results.expect(status == 400, "self-parent rejected")
        changed = copy.deepcopy(saved)
        changed["groups"] = [{"id": "gr-1", "name": "Группа"}]
        changed["cards"][1]["groupId"] = "gr-1"
        status, saved = client.put("/api/kanban?project=smartcom", changed)
        results.expect(status == 200 and saved["cards"][1]["groupId"] == "gr-1", "group assignment")

        results.section("Notifications")
        status, notifications = client.get("/api/notifications?project=smartcom")
        results.expect(status == 200 and notifications["unreadCount"] >= 1, "status change notification")
        notification_id = notifications["items"][0]["id"]
        status, remaining = client.post("/api/notifications/read?project=smartcom", {"id": notification_id})
        results.expect(status == 200 and all(item["id"] != notification_id for item in remaining["items"]), "mark notification read")
        status, _ = client.post("/api/notifications/read?project=smartcom", {"all": True})
        results.expect(status == 200, "mark all notifications read")

        results.section("Kimi sessions, prompts, messages and interactions")
        status, response = client.post("/api/cards/EPIC-1/session?project=smartcom")
        results.expect(status == 200 and response["card"]["execution"]["sessionId"], "epic session created")
        epic = response["card"]
        epic_sid = epic["execution"]["sessionId"]
        status, response = client.post("/api/cards/KAN-1/session?project=smartcom")
        child = response["card"]
        child_sid = child["execution"]["sessionId"]
        results.expect(status == 200 and child["execution"]["forkedFrom"] == epic_sid, "child uses parent fork")
        results.expect(child["execution"]["apiBaseUrl"] == mock.base_url, "actual Kimi base URL stored")

        status, models = client.get("/api/kimi/models?project=smartcom")
        results.expect(status == 200 and len(models["items"]) == 2, "models proxy")
        status, usage = client.get("/api/kimi/usage?project=smartcom")
        results.expect(status == 200 and usage["quota"]["usages"]["limit5h"]["usedRatio"] == 0.25, "usage proxy")
        status, skills = client.get("/api/cards/KAN-1/skills?project=smartcom")
        results.expect(status == 200 and skills["skills"][0]["name"] == "demo-skill", "session skills")

        fields = {
            "text": "Выполни задачу", "permissionMode": "yolo", "model": "kimi-code/k3.1-pro",
            "skills": json.dumps([{"name": "demo-skill", "path": "C:/skills/demo/SKILL.md", "args": "arg"}]),
        }
        body, headers = multipart(fields, [("files", "image.png", "image/png", b"PNG-DATA")])
        status, prompt_response = client.post("/api/cards/KAN-1/prompt?project=smartcom", body=body, headers=headers)
        results.expect(status == 200 and prompt_response["card"]["execution"]["status"] == "running", "prompt submitted")
        child = prompt_response["card"]
        results.expect(len(child["attachments"]) == 1 and child["attachments"][0]["name"] == "image.png", "attachment metadata saved")
        results.expect(mock.state.prompts[-1]["skills"][0]["args"] == "arg", "skill arguments forwarded")
        file_id = child["attachments"][0]["fileId"]

        mock.state.add_turn(child_sid, text="Результат **готов**")
        child_session = mock.state.sessions[child_sid]
        child_session["activity"] = "idle"
        child_session["last_turn_outcome"] = "completed"
        status, messages = client.get("/api/cards/KAN-1/messages?project=smartcom")
        results.expect(status == 200 and messages["card"]["execution"]["status"] == "completed", "completion refresh")
        results.expect(messages["card"]["execution"]["resultSummary"] == "Результат **готов**", "result summary captured")
        results.expect(messages["context"]["used"] == 123, "context token calculation")
        results.expect(messages["messages"][-1]["role"] == "assistant", "assistant history returned")

        child_session["activity"] = "running"
        body, headers = multipart({"text": "Очередь", "permissionMode": "yolo", "model": "kimi-code/k3.1-pro"})
        status, queued = client.post("/api/cards/KAN-1/prompt?project=smartcom", body=body, headers=headers)
        results.expect(status == 200 and queued["prompt"]["status"] == "queued", "active session queues prompt")
        status, messages = client.get("/api/cards/KAN-1/messages?project=smartcom")
        results.expect(any(item.get("status") == "queued" for item in messages["messages"]), "queued message displayed")
        child_session["_queued"] = []

        interaction_id = "interaction-1"
        child_session["pending_interaction"] = "question"
        child_session["_interaction"] = {
            "interaction_id": interaction_id, "kind": "question", "status": "pending",
            "request": {"kind": "question", "questions": [{"id": "q", "text": "Продолжить?", "options": [{"id": "yes", "label": "Да"}]}]},
        }
        status, attention = client.get("/api/cards/KAN-1/status?project=smartcom")
        results.expect(status == 200 and attention["card"]["execution"]["status"] == "attention", "pending interaction maps to attention")
        status, answered = client.post(
            f"/api/cards/KAN-1/interactions/{interaction_id}?project=smartcom",
            {"kind": "question", "answers": {"q": {"kind": "single", "option_id": "yes"}}},
        )
        results.expect(status == 200 and child_session["pending_interaction"] == "none", "interaction answer forwarded")
        child_session["activity"] = "idle"
        child_session["last_turn_outcome"] = "completed"
        status, permission = client.post("/api/cards/KAN-1/permission?project=smartcom", {"permissionMode": "manual"})
        results.expect(status == 200 and child_session["_permission"] == "manual", "permission profile updated")
        status, compacted = client.post("/api/cards/KAN-1/compact?project=smartcom", {"instruction": "коротко"})
        results.expect(status == 200 and compacted["result"]["instruction"] == "коротко", "compact forwarded")
        child_session["activity"] = "running"
        status, aborted = client.post("/api/cards/KAN-1/abort?project=smartcom")
        results.expect(status == 200 and aborted["card"]["execution"]["status"] == "cancelled", "abort updates execution")
        child_session["activity"] = "idle"

        status, downloaded = client.get(f"/api/cards/KAN-1/attachments/{file_id}?project=smartcom")
        results.expect(status == 200 and downloaded == b"PNG-DATA", "attachment downloaded")
        status, _ = client.get(f"/api/cards/EPIC-1/attachments/{file_id}?project=smartcom")
        results.expect(status == 404, "cross-card attachment denied")

        results.section("Epic sync, collect and fork recreation")
        mock.state.add_turn(epic_sid, role="user", text="Новый контекст", created_at="2999-01-01T00:00:00Z")
        status, synced = client.post("/api/cards/KAN-1/sync?project=smartcom")
        results.expect(status == 200 and "Новый контекст эпика" in mock.state.prompts[-1]["content"][0]["text"], "epic delta synced")
        status, collected = client.post("/api/cards/EPIC-1/collect?project=smartcom")
        results.expect(status == 200 and "Собери итог эпика" in mock.state.prompts[-1]["content"][0]["text"], "epic results collected")
        old_sid = child_sid
        child_session["activity"] = "idle"
        status, recreated = client.post("/api/cards/KAN-1/recreate?project=smartcom")
        results.expect(status == 200 and recreated["card"]["execution"]["sessionId"] != old_sid, "fork recreated")
        results.expect(recreated["card"]["previousSessions"][-1]["sessionId"] == old_sid, "old execution archived")
        child_sid = recreated["card"]["execution"]["sessionId"]

        results.section("Markdown, PlantUML, Skills and MCP")
        document = work / "test.md"
        document.write_text("# Заголовок\n", encoding="utf-8")
        status, loaded = client.get("/api/files/markdown?path=test.md&project=smartcom")
        results.expect(status == 200 and loaded["content"] == "# Заголовок\n", "relative Markdown read")
        status, written = client.post("/api/files/markdown?project=smartcom", {"path": str(document), "content": "# Новый\n"})
        results.expect(status == 200 and document.with_suffix(".md.bak").read_text(encoding="utf-8") == "# Заголовок\n", "Markdown backup created")
        status, _ = client.get("/api/files/markdown?path=test.txt&project=smartcom")
        results.expect(status == 400, "invalid Markdown extension rejected")
        diagram = work / "test.puml"
        diagram.write_text("@startuml\nAlice -> Bob: test\n@enduml\n", encoding="utf-8")
        status, written = client.post("/api/files/plantuml?project=smartcom", {"path": str(diagram), "content": diagram.read_text(encoding="utf-8")})
        results.expect(status == 200 and diagram.with_suffix(".puml.bak").is_file(), "PlantUML file backup")
        status, _ = client.post("/api/plantuml/render?project=smartcom", {"source": "@startuml\n!include https://evil\n@enduml"})
        results.expect(status == 400, "PlantUML external include rejected")
        if shutil.which("java") and not args.skip_plantuml:
            status, rendered = client.post("/api/plantuml/render?project=smartcom", {"source": "@startuml\nAlice -> Bob: Привет\n@enduml"})
            results.expect(status == 200 and rendered.get("mediaType") == "image/svg+xml" and rendered.get("image"), "PlantUML SVG rendered")
        else:
            results.skip("PlantUML SVG rendered", "Java unavailable or explicitly skipped")

        skill_source = temp_root / "skill-source"
        skill_source.mkdir()
        (skill_source / "SKILL.md").write_text("---\nname: demo-copy\ndescription: Demo copy\n---\n\nBody\n", encoding="utf-8")
        status, added = client.post("/api/project/skills?project=smartcom", {"path": str(skill_source)})
        results.expect(status == 200 and (work / ".agents/skills/demo-copy/SKILL.md").is_file(), "project Skill copied")
        status, _ = client.post("/api/project/skills?project=smartcom", {"path": str(skill_source)})
        results.expect(status == 409, "duplicate Skill rejected")
        standalone = work / ".agents/skills/standalone.md"
        standalone.write_text("---\nname: standalone\ndescription: File skill\n---\n", encoding="utf-8")
        status, skill_list = client.get("/api/project/skills?project=smartcom")
        results.expect(status == 200 and {item["name"] for item in skill_list["items"]} == {"demo-copy", "standalone"}, "directory and file Skills listed")

        status, mcp = client.post("/api/project/mcp?project=smartcom", {"action": "upsert", "name": "docs", "transport": "http", "target": "https://example/mcp", "bearerTokenEnvVar": "DOCS_TOKEN", "enabled": True})
        results.expect(status == 200 and mcp["items"][0]["transport"] == "http", "HTTP MCP upsert")
        status, mcp = client.post("/api/project/mcp?project=smartcom", {"action": "upsert", "name": "local", "transport": "stdio", "target": "npx", "args": ["-y", "server"], "enabled": True})
        results.expect(status == 200 and any(item["name"] == "local" for item in mcp["items"]), "stdio MCP upsert")
        status, mcp = client.post("/api/project/mcp?project=smartcom", {"action": "upsert", "name": "legacy", "transport": "sse", "target": "https://example/sse", "enabled": False})
        results.expect(status == 200 and any(item["transport"] == "sse" for item in mcp["items"]), "SSE MCP upsert")
        status, _ = client.post("/api/project/mcp?project=smartcom", {"action": "upsert", "name": "bad name", "transport": "http", "target": "https://example"})
        results.expect(status == 400, "invalid MCP name rejected")
        status, toggled = client.post("/api/project/mcp?project=smartcom", {"action": "toggle", "name": "docs", "enabled": False})
        results.expect(status == 200 and not next(item for item in toggled["items"] if item["name"] == "docs")["enabled"], "MCP toggle")
        status, tested = client.post("/api/project/mcp/test?project=smartcom", {"name": "docs"})
        results.expect(status == 200 and tested["success"] and "abcdef" not in tested["output"] and "postgres://" not in tested["output"], "MCP test redacts secrets")
        status, remaining = client.post("/api/project/mcp?project=smartcom", {"action": "delete", "name": "legacy"})
        results.expect(status == 200 and all(item["name"] != "legacy" for item in remaining["items"]), "MCP delete")

        results.section("Projects and workspace links")
        second = temp_root / "second"
        additional = temp_root / "additional"
        second.mkdir()
        additional.mkdir()
        status, created = client.post("/api/projects", {"name": "Second", "workspaces": [str(second), str(additional)], "root": str(second)})
        results.expect(status == 200 and created["created"], "second project created")
        second_id = created["project"]["id"]
        links = list((second / "workspaces").iterdir())
        results.expect(len(links) == 1 and Path(links[0]).resolve() == additional.resolve(), "additional workspace linked")
        status, second_board = client.get(f"/api/kanban?project={second_id}")
        second_board["cards"] = [{"kind": "task", "title": "Uses additional", "column": "Черновик", "workspace": str(additional)}]
        status, second_board = client.put(f"/api/kanban?project={second_id}", second_board)
        results.expect(status == 200, "second project board isolated")
        status, used_conflict = client.put(f"/api/project/workspaces?project={second_id}", {"workspaces": [str(second)], "root": str(second)})
        results.expect(status == 409 and "KAN-1" in used_conflict["error"], "workspace used by card cannot be removed")
        second_board["cards"][0]["workspace"] = str(second)
        status, second_board = client.put(f"/api/kanban?project={second_id}", second_board)
        ordinary = second / "workspaces" / "keep.txt"
        ordinary.write_text("keep", encoding="utf-8")
        status, updated = client.put(f"/api/project/workspaces?project={second_id}", {"workspaces": [str(second)], "root": str(second)})
        results.expect(status == 200 and ordinary.read_text(encoding="utf-8") == "keep", "ordinary workspace entry preserved")
        results.expect(not any(module.is_workspace_link(path) for path in (second / "workspaces").iterdir()), "removed workspace link deleted")

        third = temp_root / "third"
        third.mkdir()
        third_board = copy.deepcopy(initial)
        third_board["cards"] = []
        third_board["project"] = "Third"
        third_board["revision"] = 0
        (third / "kanban.json").write_text(json.dumps(third_board, ensure_ascii=False), encoding="utf-8")
        status, connected = client.post("/api/projects", {"path": str(third / "kanban.json")})
        results.expect(status == 200 and not connected["created"], "existing board connected")
        count = len(connected["projects"])
        status, reconnected = client.post("/api/projects", {"path": str(third)})
        results.expect(status == 200 and len(reconnected["projects"]) == count, "reconnect does not duplicate registry")

        results.section("WebSocket event transformation")
        events = module.KimiEvents(client=kimi_client)
        events.handle_event({"type": "context", "agent_id": "main", "session_id": child_sid, "context_tokens": 42, "max_context_tokens": 1000})
        last = module.STREAM_EVENTS[-1]
        results.expect(last[1] == "context" and last[2]["context"] == {"used": 42, "limit": 1000}, "context WS event transformed")
        events.handle_event({"type": "item.ended", "agent_id": "main", "session_id": child_sid, "item": {"type": "system", "kind": "compaction", "tokens_after": 20, "tokens_before": 42, "trigger": "manual"}})
        results.expect(module.STREAM_EVENTS[-1][1] == "compaction" and module.STREAM_EVENTS[-1][2]["tokensAfter"] == 20, "compaction WS event transformed")
        events.close()

        status, _ = client.get("/does-not-exist")
        results.expect(status == 404, "unknown route rejected")
    except Exception as error:
        exit_code = 1
        print(f"\nFAIL {type(error).__name__}: {error}", file=sys.stderr)
        import traceback
        traceback.print_exc()
    finally:
        if board_server:
            board_server.shutdown()
            board_server.server_close()
        if board_thread:
            board_thread.join(timeout=5)
        mock.shutdown()
        mock.server_close()
        mock_thread.join(timeout=5)
        if args.keep_temp:
            print(f"Temporary validation tree: {temp_root}")
        else:
            shutil.rmtree(temp_root, ignore_errors=True)

    print(f"\nResult: {results.passed} passed, {results.skipped} skipped")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
