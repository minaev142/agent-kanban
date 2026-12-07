import http.client
import json
import mimetypes
import os
import threading
import urllib.parse
import uuid
from pathlib import Path


class KimiError(RuntimeError):
    pass


class KimiClient:
    def __init__(self, base_url="http://127.0.0.1:58627"):
        self.base_url = base_url.rstrip("/")
        self._connection = None
        self._connection_lock = threading.Lock()

    @property
    def token_path(self):
        home = Path(os.environ.get("KIMI_CODE_HOME", Path.home() / ".kimi-code"))
        return home / "server.token"

    @classmethod
    def discover_desktop(cls):
        home = Path(os.environ.get("KIMI_CODE_HOME", Path.home() / ".kimi-code"))
        instances = home / "server" / "instances"
        records = []
        for path in instances.glob("*.json"):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                if record.get("product") == "kimi-code-desktop" and record.get("port"):
                    records.append(record)
            except (OSError, ValueError):
                continue
        records.sort(key=lambda item: item.get("started_at", 0), reverse=True)
        for record in records:
            host = record.get("host", "127.0.0.1")
            if host == "0.0.0.0":
                host = "127.0.0.1"
            elif host in ("::1", "::"):
                host = "[::1]"
            client = cls(f"http://{host}:{record['port']}")
            try:
                client.health()
                client.get("/api/v1/kap.md", timeout=3)
                return client
            except KimiError:
                client.close()
                continue
        return None

    def token(self):
        try:
            value = self.token_path.read_text(encoding="utf-8").strip()
        except OSError as error:
            raise KimiError("Не найден токен локального сервера Kimi Code") from error
        if not value:
            raise KimiError("Токен локального сервера Kimi Code пуст")
        return value

    def close(self):
        with self._connection_lock:
            if self._connection:
                self._connection.close()
                self._connection = None

    def _perform(self, method, path, body, headers, timeout):
        parsed = urllib.parse.urlsplit(self.base_url)
        with self._connection_lock:
            for attempt in range(2):
                try:
                    if self._connection is None:
                        self._connection = http.client.HTTPConnection(
                            parsed.hostname, parsed.port, timeout=timeout
                        )
                    self._connection.timeout = timeout
                    self._connection.request(method, path, body=body, headers=headers)
                    response = self._connection.getresponse()
                    content = response.read()
                    return response.status, content, response.getheader("Content-Type", "")
                except (OSError, http.client.HTTPException) as error:
                    if self._connection:
                        self._connection.close()
                        self._connection = None
                    if attempt == 1:
                        raise KimiError(f"Не удалось обратиться к Kimi Code: {error}") from error

    def health(self):
        try:
            status, content, _ = self._perform("GET", "/api/v1/healthz", None, {}, 3)
            if status != 200:
                raise KimiError(f"Локальный сервер Kimi Code вернул HTTP {status}")
            return json.loads(content.decode("utf-8")).get("data", {})
        except (KimiError, ValueError, UnicodeDecodeError) as error:
            raise KimiError("Локальный сервер Kimi Code недоступен") from error

    def request(self, method, path, payload=None, timeout=60):
        headers = {"Authorization": f"Bearer {self.token()}"}
        data = None
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        status, content, content_type = self._perform(method, path, data, headers, timeout)
        if status >= 400:
            try:
                result = json.loads(content.decode("utf-8"))
                message = result.get("msg") or result.get("error") or str(status)
            except (ValueError, UnicodeDecodeError):
                message = f"Kimi Code вернул HTTP {status}"
            raise KimiError(message)
        try:
            if "application/json" not in content_type:
                return content
            result = json.loads(content.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as error:
            raise KimiError("Kimi Code вернул некорректный JSON") from error
        if isinstance(result, dict) and result.get("code", 0) != 0:
            raise KimiError(result.get("msg") or f"Ошибка Kimi Code {result.get('code')}")
        return result.get("data") if isinstance(result, dict) and "data" in result else result

    def get(self, path, timeout=30):
        return self.request("GET", path, timeout=timeout)

    def post(self, path, payload=None, timeout=60):
        return self.request("POST", path, payload if payload is not None else {}, timeout=timeout)

    def upload(self, name, content, media_type):
        boundary = f"----SmartComKanban-{uuid.uuid4().hex}"
        safe_name = name.replace('"', "")
        media_type = media_type or mimetypes.guess_type(name)[0] or "application/octet-stream"
        parts = [
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"name\"\r\n\r\n{name}\r\n".encode("utf-8"),
            (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
                f"filename=\"{safe_name}\"\r\nContent-Type: {media_type}\r\n\r\n"
            ).encode("utf-8"),
            content,
            f"\r\n--{boundary}--\r\n".encode("utf-8"),
        ]
        headers = {
            "Authorization": f"Bearer {self.token()}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        }
        status, response_content, _ = self._perform(
            "POST", "/api/v1/files", b"".join(parts), headers, 120
        )
        try:
            result = json.loads(response_content.decode("utf-8"))
            message = result.get("msg") or f"HTTP {status}"
        except (ValueError, UnicodeDecodeError):
            message = f"Загрузка файла завершилась с HTTP {status}"
        if status >= 400:
            raise KimiError(message)
        if result.get("code", 0) != 0:
            raise KimiError(result.get("msg") or "Ошибка загрузки файла")
        metadata = result["data"]
        metadata["media_type"] = metadata.get("media_type") or media_type
        return metadata
