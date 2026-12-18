import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = Path(os.getenv("STATE_FILE", ROOT / "logs" / "state.json"))
LOG_PATH = Path(os.getenv("LOG_DIR", ROOT / "logs")) / "bot.log"


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def read_logs(limit: int = 200, correlation_id: str | None = None) -> list[dict]:
    if not LOG_PATH.exists():
        return []
    entries: list[dict] = []
    try:
        lines = LOG_PATH.read_text(encoding="utf-8").splitlines()[-limit:]
    except OSError:
        return []
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if correlation_id and entry.get("correlation_id") != correlation_id:
            continue
        entries.append(entry)
    return entries


class Handler(BaseHTTPRequestHandler):
    def send_json(self, status: int, payload: object) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/state":
            self.send_json(200, read_json(STATE_PATH))
            return
        if parsed.path == "/api/logs":
            query = parse_qs(parsed.query)
            correlation_id = (query.get("correlation_id") or [None])[0]
            try:
                limit = int((query.get("limit") or ["200"])[0])
            except ValueError:
                limit = 200
            self.send_json(200, {"logs": read_logs(limit, correlation_id)})
            return
        if parsed.path == "/api/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            try:
                self.wfile.write(f"data: {json.dumps(read_json(STATE_PATH))}\n\n".encode())
                self.wfile.flush()
            except (BrokenPipeError, OSError):
                pass
            return
        if parsed.path in ("", "/"):
            parsed_path = ROOT / "ui" / "frontend" / "index.html"
        else:
            parsed_path = ROOT / "ui" / "frontend" / parsed.path.lstrip("/")
        if parsed_path.is_file():
            body = parsed_path.read_bytes()
            content_type = "text/html" if parsed_path.suffix == ".html" else "application/javascript"
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_json(404, {"error": "not_found"})

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/control":
            self.send_json(404, {"error": "not_found"})
            return
        token = os.getenv("UI_CONTROL_TOKEN")
        if not token or self.headers.get("Authorization") != f"Bearer {token}":
            self.send_json(401, {"error": "unauthorized"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, json.JSONDecodeError):
            self.send_json(400, {"error": "invalid_json"})
            return
        action = payload.get("action")
        if payload.get("confirm") is not True or action not in ("pause", "resume", "dry_run_on", "dry_run_off"):
            self.send_json(400, {"error": "confirmation_required_or_invalid_action"})
            return
        state = read_json(STATE_PATH)
        state["control_request"] = action
        state["control_confirmed"] = True
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        temporary = STATE_PATH.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(state, sort_keys=True), encoding="utf-8")
        temporary.replace(STATE_PATH)
        self.send_json(200, {"accepted": True, "action": action})

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    port = int(os.getenv("UI_PORT", "8001"))
    host = os.getenv("UI_HOST", "127.0.0.1")
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
