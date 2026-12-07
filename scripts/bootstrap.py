#!/usr/bin/env python3
"""Install the normative Kimi Kanban snapshot into a new or empty directory."""

import argparse
import json
import os
import re
import shutil
import sys
import uuid
from datetime import date
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
APP_SOURCE = SKILL_ROOT / "assets" / "app"
TEMPLATES = SKILL_ROOT / "templates"
REQUIRED = [
    "kanban_server.py", "kimi_client.py", "kimi_ws_bridge.cjs",
    "kanban.html", "kanban.css", "kanban.js", "start_kanban.cmd",
    "start_kanban.sh", "kanban_tray.ps1", "kanban_tray.vbs", "assets/favicon.png",
    "assets/favicon.ico", "vendor/plantuml.jar",
]


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def command_status(command):
    path = shutil.which(command)
    return f"OK   {command}: {path}" if path else f"WARN {command}: not found in PATH"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, help="New or empty installation directory")
    parser.add_argument("--project-name", default="Kimi Kanban")
    parser.add_argument("--project-id", default="smartcom")
    args = parser.parse_args()

    if sys.version_info < (3, 10):
        raise SystemExit("Python 3.10+ is required; Python 3.12+ is recommended")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", args.project_id):
        raise SystemExit("--project-id must match [a-z0-9][a-z0-9-]*")
    if not args.project_name.strip():
        raise SystemExit("--project-name must not be empty")
    missing = [name for name in REQUIRED if not (APP_SOURCE / name).is_file()]
    if missing:
        raise SystemExit(f"Incomplete skill snapshot: {', '.join(missing)}")

    target = Path(args.target).expanduser().resolve()
    if target.exists():
        if not target.is_dir():
            raise SystemExit(f"Target is not a directory: {target}")
        if any(target.iterdir()):
            raise SystemExit(f"Target must be empty; refusing to overwrite: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.parent / f".{target.name}.bootstrap-{uuid.uuid4().hex[:8]}"

    try:
        shutil.copytree(APP_SOURCE, staging)
        if os.name != "nt":
            (staging / "start_kanban.sh").chmod(0o755)
        board = json.loads((TEMPLATES / "kanban.json").read_text(encoding="utf-8"))
        board["project"] = args.project_name.strip()
        board["updated"] = date.today().isoformat()
        write_json(staging / "kanban.json", board)
        write_json(staging / "kanban_notifications.json", [])
        root = str(target)
        write_json(staging / "kanban_projects.json", [{
            "id": args.project_id,
            "name": args.project_name.strip(),
            "root": root,
            "dataFile": str(target / "kanban.json"),
            "workspaces": [root],
        }])
        (staging / "open_kanban.url").write_text(
            "[InternetShortcut]\nURL=http://127.0.0.1:8766/\n", encoding="utf-8"
        )

        if target.exists():
            created = []
            try:
                for item in staging.iterdir():
                    destination = target / item.name
                    shutil.move(str(item), str(destination))
                    created.append(destination)
            except Exception:
                for item in reversed(created):
                    if item.is_dir() and not item.is_symlink():
                        shutil.rmtree(item, ignore_errors=True)
                    else:
                        item.unlink(missing_ok=True)
                raise
            staging.rmdir()
        else:
            os.replace(staging, target)
    except Exception:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        raise

    print(f"Installed Kimi Kanban in {target}")
    print(command_status("node") + " (realtime WebSocket)")
    print(command_status("java") + " (PlantUML)")
    print(command_status("kimi") + " (agent sessions; running Desktop also works)")
    if os.name == "nt":
        print(command_status("powershell") + " (tray and native path dialogs)")
        print(f"Run: {target / 'start_kanban.cmd'}")
    else:
        print(f"Run: {target / 'start_kanban.sh'}")
        print(f"Foreground alternative: python3 {target / 'kanban_server.py'} --port 8766")
        print("Unix headless launcher and symlink workspaces are available; Windows tray/native picker are not required.")
    print("Board URL: http://127.0.0.1:8766")


if __name__ == "__main__":
    main()
