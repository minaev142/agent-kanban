#!/usr/bin/env python3
"""Credential-free in-memory Kimi API double for isolated integration checks."""

import copy
import json
import threading
import uuid
from datetime import datetime, timezone
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def utcnow():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class MockKimiState:
    def __init__(self):
        self.lock = threading.RLock()
        self.sessions = {}
        self.files = {}
        self.uploads = []
        self.prompts = []
        self.mcp_tests = []
        self.counter = 0

    def new_session(self, payload, parent=None):
        with self.lock:
            self.counter += 1
            session_id = f"session_mock-{self.counter}"
            parent_messages = copy.deepcopy(parent.get("_messages", [])) if parent else []
            session = {
                "id": session_id,
                "title": payload.get("title") or session_id,
                "cwd": payload.get("cwd") or (parent or {}).get("cwd") or "",
                "metadata": payload.get("metadata") or {},
                "updated_at": utcnow(),
                "activity": "idle",
                "pending_interaction": "none",
                "last_turn_outcome": None,
                "last_prompt": "",
                "_messages": parent_messages,
                "_queued": [],
                "_interaction": None,
                "_permission": (payload.get("agent_config") or {}).get("permission_mode", "yolo"),
                "_forked_from": parent.get("id") if parent else None,
            }
            self.sessions[session_id] = session
            return session

    def public_session(self, session):
        return {key: copy.deepcopy(value) for key, value in session.items() if not key.startswith("_")}

    def add_turn(self, session_id, role="assistant", text="Готово", ordinal=None, usage=None, created_at=None):
        with self.lock:
            session = self.sessions[session_id]
            ordinal = ordinal if ordinal is not None else len(session["_messages"]) + 1
            created_at = created_at or utcnow()
            item_type = "assistant_message" if role == "assistant" else "user_message"
            turn = {
                "ordinal": ordinal,
                "started_at": created_at,
                "ended_at": created_at,
                "error": None,
                "items": [{
                    "item_id": f"item-{session_id}-{ordinal}-{uuid.uuid4().hex[:6]}",
                    "type": item_type,
                    "text": text,
                    "created_at": created_at,
                }],
                "steps": [{
                    "started_at": created_at,
                    "ended_at": created_at,
                    "usage": usage if usage is not None else {
                        "input_other": 100,
                        "input_cache_read": 20,
                        "input_cache_creation": 3,
                    },
                }],
            }
            session["_messages"].append(turn)
            session["updated_at"] = created_at
            return turn


class MockKimiServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address=("127.0.0.1", 0)):
        super().__init__(address, MockKimiHandler)
        self.state = MockKimiState()

    @property
    def base_url(self):
        return f"http://127.0.0.1:{self.server_address[1]}"


class MockKimiHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    @property
    def state(self):
        return self.server.state

    def read_body(self):
        return self.rfile.read(int(self.headers.get("Content-Length", "0")))

    def json_body(self):
        return json.loads(self.read_body().decode("utf-8"))

    def send_json(self, data, status=200, envelope=True):
        value = {"code": 0, "data": data} if envelope else data
        content = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def send_error_json(self, status, message):
        content = json.dumps({"code": status, "msg": message}, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def authorized(self):
        if self.path == "/api/v1/healthz":
            return True
        if self.headers.get("Authorization") != "Bearer test-token":
            self.send_error_json(401, "invalid token")
            return False
        return True

    def do_GET(self):
        if not self.authorized():
            return
        from urllib.parse import parse_qs, unquote, urlsplit
        parsed = urlsplit(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        if path == "/api/v1/healthz":
            self.send_json({"status": "ok"})
        elif path == "/api/v1/kap.md":
            self.send_json({"product": "mock-kimi"})
        elif path == "/api/v1/models":
            self.send_json({"items": [
                {"model": "kimi-code/k3.1-pro", "display_name": "K3.1 Pro", "max_context_size": 200000},
                {"model": "kimi-code/other", "display_name": "Other", "max_context_size": 100000},
            ]})
        elif path == "/api/v1/oauth/usage":
            self.send_json({"quota": {"usages": {
                "limit5h": {"usedRatio": 0.25, "resetAt": "2026-12-07T12:00:00Z"},
                "monthCode": {"usedRatio": 0.5, "resetAt": "2027-01-01T00:00:00Z"},
                "monthTotal": {"usedRatio": 0.6, "resetAt": "2027-01-01T00:00:00Z"},
            }}})
        elif path.startswith("/api/v1/files/"):
            file_id = unquote(path.rsplit("/", 1)[1])
            item = self.state.files.get(file_id)
            if not item:
                self.send_error_json(404, "file not found")
                return
            self.send_response(200)
            self.send_header("Content-Type", item["media_type"])
            self.send_header("Content-Length", str(len(item["content"])))
            self.end_headers()
            self.wfile.write(item["content"])
        elif path.startswith("/api/v1/sessions/"):
            parts = path.split("/")
            session_id = unquote(parts[4])
            session = self.state.sessions.get(session_id)
            if not session:
                self.send_error_json(404, "session not found")
            elif len(parts) == 5:
                self.send_json(self.state.public_session(session))
            elif parts[5:] == ["prompts"]:
                self.send_json({"queued": copy.deepcopy(session["_queued"])})
            elif parts[5:] == ["skills"]:
                self.send_json({"skills": [
                    {"name": "demo-skill", "description": "Demo", "path": "C:/skills/demo/SKILL.md", "source": "project"},
                    {"name": "cli-only", "description": "CLI", "path": "C:/skills/cli/SKILL.md", "source": "project", "scopes": ["cli"]},
                ]})
            elif parts[5:] == ["interactions"]:
                items = [copy.deepcopy(session["_interaction"])] if session["_interaction"] else []
                self.send_json({"items": items})
            elif parts[5:] == ["agents", "main", "turns"]:
                page_size = int(query.get("page_size", ["30"])[0])
                before = int(query["before_ordinal"][0]) if "before_ordinal" in query else None
                turns = session["_messages"]
                eligible = [turn for turn in turns if before is None or turn["ordinal"] < before]
                page = eligible[-page_size:]
                self.send_json({"turns": copy.deepcopy(page), "has_more": len(eligible) > len(page)})
            else:
                self.send_error_json(404, "unknown session endpoint")
        else:
            self.send_error_json(404, "not found")

    def do_POST(self):
        if not self.authorized():
            return
        from urllib.parse import unquote, urlsplit
        path = urlsplit(self.path).path
        if path == "/api/v1/sessions":
            session = self.state.new_session(self.json_body())
            self.send_json(self.state.public_session(session))
            return
        if path == "/api/v1/files":
            content_type = self.headers.get("Content-Type", "")
            raw = self.read_body()
            message = BytesParser(policy=default).parsebytes(
                f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("ascii") + raw
            )
            fields = {}
            uploaded = None
            for part in message.iter_parts():
                name = part.get_param("name", header="content-disposition")
                payload = part.get_payload(decode=True) or b""
                filename = part.get_filename()
                if filename:
                    file_id = f"f_mock-{uuid.uuid4().hex}"
                    uploaded = {
                        "id": file_id,
                        "name": Path(filename).name,
                        "media_type": part.get_content_type(),
                        "size": len(payload),
                        "created_at": utcnow(),
                    }
                    self.state.files[file_id] = {**uploaded, "content": payload}
                elif name:
                    fields[name] = payload.decode(part.get_content_charset() or "utf-8")
            if not uploaded:
                self.send_error_json(400, "file missing")
                return
            uploaded["name"] = fields.get("name") or uploaded["name"]
            self.state.uploads.append(uploaded)
            self.send_json(uploaded)
            return
        if path == "/api/v1/mcp/servers:test":
            payload = self.json_body()
            self.state.mcp_tests.append(payload)
            self.send_json({"success": True, "output": "connected postgres://user:pass@host/db token=abcdef password: hidden"})
            return
        if path.startswith("/api/v1/sessions/"):
            parts = path.split("/")
            session_segment = unquote(parts[4])
            session_id, separator, inline_action = session_segment.partition(":")
            session = self.state.sessions.get(session_id)
            suffix = inline_action if separator else None
            if suffix == "fork":
                parent = session
                if not parent:
                    self.send_error_json(404, "parent not found")
                    return
                child = self.state.new_session(self.json_body(), parent=parent)
                self.send_json(self.state.public_session(child))
                return
            if not session:
                self.send_error_json(404, "session not found")
                return
            if suffix == "compact":
                payload = self.json_body()
                self.send_json({"status": "started", "instruction": payload.get("instruction", "")})
                return
            if suffix == "cancel":
                session["activity"] = "idle"
                session["last_turn_outcome"] = "cancelled"
                self.send_json({"status": "cancelled"})
                return
            if len(parts) == 7 and parts[5] == "interactions":
                interaction_id = unquote(parts[6])
                current = session["_interaction"] or {}
                current_id = current.get("interaction_id") or current.get("id")
                if current_id != interaction_id:
                    self.send_error_json(404, "interaction not found")
                    return
                payload = self.json_body()
                session["_interaction"] = None
                session["pending_interaction"] = "none"
                self.send_json({"status": "answered", "answer": payload})
                return
            if len(parts) == 6 and parts[5] == "prompts":
                payload = self.json_body()
                self.state.prompts.append({"session_id": session_id, **copy.deepcopy(payload)})
                content = payload.get("content") or []
                text = next((part.get("text", "") for part in content if part.get("type") == "text"), "")
                session["last_prompt"] = text
                result = {
                    "prompt_id": payload.get("prompt_id"),
                    "user_message_id": f"user-{uuid.uuid4().hex}",
                    "content": content,
                    "created_at": utcnow(),
                }
                if session["activity"] != "idle":
                    result["status"] = "queued"
                    session["_queued"].append(result)
                else:
                    result["status"] = "accepted"
                self.send_json(result)
                return
            if len(parts) == 6 and parts[5] == "profile":
                payload = self.json_body()
                session["_permission"] = payload.get("agent_config", {}).get("permission_mode")
                self.send_json({"status": "updated"})
                return
        self.send_error_json(404, "not found")


if __name__ == "__main__":
    server = MockKimiServer()
    print(server.base_url, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
