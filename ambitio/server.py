from __future__ import annotations

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict
from urllib.parse import urlparse

from .pipeline import draft_from_payload, ingest_text_documents, record_operator_edit, run_demo


ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
RUNTIME_DIR = ROOT_DIR / "data" / "runtime"


def json_response(handler: BaseHTTPRequestHandler, status: int, payload: Dict[str, Any]) -> None:
    body = json.dumps(payload, indent=2).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.send_header("Access-Control-Allow-Headers", "Content-Type")
    handler.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
    handler.end_headers()
    handler.wfile.write(body)


def text_response(handler: BaseHTTPRequestHandler, status: int, content: str, content_type: str = "text/html; charset=utf-8") -> None:
    body = content.encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def read_json(handler: BaseHTTPRequestHandler) -> Dict[str, Any]:
    length = int(handler.headers.get("Content-Length", "0"))
    raw = handler.rfile.read(length) if length else b"{}"
    if not raw:
        return {}
    return json.loads(raw.decode("utf-8"))


class AmbitioHandler(BaseHTTPRequestHandler):
    server_version = "AmbitioHTTP/1.0"

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path in {"/", "/index.html"}:
            html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
            text_response(self, HTTPStatus.OK, html)
            return
        if parsed.path in {"/docs", "/docs.html"}:
            html = (WEB_DIR / "docs.html").read_text(encoding="utf-8")
            text_response(self, HTTPStatus.OK, html)
            return
        if parsed.path == "/app.js":
            js = (WEB_DIR / "app.js").read_text(encoding="utf-8")
            text_response(self, HTTPStatus.OK, js, "application/javascript; charset=utf-8")
            return
        if parsed.path == "/styles.css":
            css = (WEB_DIR / "styles.css").read_text(encoding="utf-8")
            text_response(self, HTTPStatus.OK, css, "text/css; charset=utf-8")
            return
        if parsed.path == "/api/health":
            json_response(self, HTTPStatus.OK, {"status": "ok"})
            return
        json_response(self, HTTPStatus.NOT_FOUND, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        try:
            payload = read_json(self)
        except json.JSONDecodeError as exc:
            json_response(self, HTTPStatus.BAD_REQUEST, {"error": f"invalid_json: {exc.msg}"})
            return

        if parsed.path == "/api/ingest":
            documents = payload.get("documents", [])
            if not isinstance(documents, list):
                json_response(self, HTTPStatus.BAD_REQUEST, {"error": "`documents` must be a list"})
                return
            index_payload = ingest_text_documents(documents)
            json_response(self, HTTPStatus.OK, index_payload)
            return

        if parsed.path == "/api/draft":
            documents = payload.get("documents", [])
            task = payload.get("task", "")
            memory_path = payload.get("memory_path")
            top_k = int(payload.get("top_k", 5))
            if not isinstance(documents, list):
                json_response(self, HTTPStatus.BAD_REQUEST, {"error": "`documents` must be a list"})
                return
            if not task:
                json_response(self, HTTPStatus.BAD_REQUEST, {"error": "`task` is required"})
                return
            index_payload = ingest_text_documents(documents)
            draft = draft_from_payload(
                index_payload,
                task=task,
                memory_path=Path(memory_path) if memory_path else None,
                top_k=top_k,
            )
            json_response(self, HTTPStatus.OK, {"index": index_payload, "draft": draft.to_dict()})
            return

        if parsed.path == "/api/learn":
            memory_path = Path(payload.get("memory_path", RUNTIME_DIR / "edit_memory.jsonl"))
            task = payload.get("task", "")
            original = payload.get("original", "")
            edited = payload.get("edited", "")
            if not task or not original or not edited:
                json_response(self, HTTPStatus.BAD_REQUEST, {"error": "`task`, `original`, and `edited` are required"})
                return
            report = record_operator_edit(memory_path, task=task, original=original, edited=edited)
            json_response(self, HTTPStatus.OK, report)
            return

        if parsed.path == "/api/demo":
            report = run_demo(ROOT_DIR)
            json_response(self, HTTPStatus.OK, report)
            return

        json_response(self, HTTPStatus.NOT_FOUND, {"error": "not_found"})

    def log_message(self, format: str, *args: Any) -> None:
        return


def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((host, port), AmbitioHandler)
    print(f"Ambitio server running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
