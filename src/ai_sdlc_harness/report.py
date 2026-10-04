"""Read-only local reporting; no command or filesystem mutation endpoints."""

from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from .constants import TASK_ARTIFACT_FILENAMES
from .review import ReviewError, display_text, display_value, inspect_reviews, safe_read, task_prefix
from .report_ui import HTML, SCRIPT, STYLE
from .status import workflow_status_document
from .workflow import resolve_workflow_state


ARTIFACTS = (*TASK_ARTIFACT_FILENAMES, "preflight.md", "spec.md", "requirements.yaml",
             "test-contract-review.md", "generated/agent-workset.md", "generated/context-manifest.yaml",
             "evidence-report.md", "validation-report.md")


def _excerpt(root: Path, name: str, line: int | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"path": name, "state": "missing", "text": "", "start_line": 1}
    try:
        data = safe_read(root, name)
        if data is None:
            return result
        text = data.decode("utf-8")
        if "\x00" in text:
            raise ReviewError("Binary content.")
        # Redact before slicing so an excerpt starting inside a key cannot leak it.
        text = display_text(text)
        lines = text.splitlines()
        if line is not None and line > len(lines):
            return {**result, "state": "unresolved", "text": "The recorded line is outside the current file."}
        start = max(0, (line or 1) - 8)
        chosen = lines[start:start + 120]
        excerpt = "\n".join(chosen)
        result.update(state="present", text=excerpt[:20_000], start_line=start + 1,
                      total_lines=len(lines), truncated=start > 0 or start + len(chosen) < len(lines) or len(excerpt) > 20_000)
    except (OSError, ValueError):
        result.update(state="unreadable", text="File unavailable: unsafe path, encoding, or inspection limit.")
    return result


def _collect(root: Path, slug: str | None) -> dict[str, Any]:
    state = resolve_workflow_state(root, slug)
    workflow = workflow_status_document(state)
    doc: dict[str, Any] = {
        "report_schema_version": 1, "project": root.resolve().name,
        "workflow": workflow, "reviews": {"state": "not_requested", "records": [], "omitted": 0},
        "artifacts": [], "sources": [], "references": [],
        "coverage": "Workflow findings are a bounded summary. Inspect the supporting artifacts for full details.",
    }
    if state.selected_task is None:
        return doc
    prefix = task_prefix(root, state.selected_task)
    # Retain hashes internally so double inspection detects edits beyond excerpts.
    observations: dict[str, str | None] = {}
    from .files import sha256_bytes

    for filename in ARTIFACTS:
        path = f"{prefix}/{filename}"
        item = _excerpt(root, path)
        item["role"] = "Source record" if filename in TASK_ARTIFACT_FILENAMES else "Generated report"
        doc["artifacts"].append(item)
        try:
            data = safe_read(root, path)
            observations[path] = sha256_bytes(data) if data is not None else None
        except (OSError, ValueError):
            observations[path] = "unreadable"
    try:
        doc["reviews"] = inspect_reviews(root, state.selected_task)
    except (OSError, ValueError):
        doc["reviews"] = {"state": "invalid", "records": [], "omitted": 0, "error": "Review location is unreadable or unsafe."}
    records = doc["reviews"]["records"]
    if records:
        latest = records[0]
        for name in latest.get("selected_files", []):
            doc["sources"].append(_excerpt(root, name))
        result = latest.get("result") or {}
        for finding in result.get("findings", []):
            if finding["path"]:
                ref = {"path": finding["path"], "line": finding["line"], "state": "stale", "text": "Candidate changed; re-review before using this location.", "start_line": 1}
                if latest["state"] == "current":
                    ref = {**_excerpt(root, finding["path"], finding["line"]), "line": finding["line"]}
                doc["references"].append(ref)
    doc["_observations"] = observations
    return doc


def report_document(root: Path, slug: str | None = None) -> dict[str, Any]:
    """Double-inspect with a bounded retry, refusing a visibly moving snapshot."""
    for _ in range(2):
        before = _collect(root, slug)
        after = _collect(root, slug)
        if before == after:
            after.pop("_observations", None)
            after["inspected_at"] = datetime.now(timezone.utc).isoformat()
            return display_value(after)
    raise ReviewError("Project inputs changed during inspection. Refresh when the files are stable.")


def create_report_server(root: Path, slug: str | None = None, port: int = 0) -> ThreadingHTTPServer:
    """Bind IPv4 loopback; capability URL, host/origin checks, and no CORS."""
    root = root.resolve()
    # Validate selection before advertising a URL. Never generate missing data.
    report_document(root, slug)
    capability = secrets.token_urlsafe(32)
    prefix = f"/{capability}/"

    class Handler(BaseHTTPRequestHandler):
        server_version = "HarnessReport"
        sys_version = ""

        def log_message(self, *args: Any) -> None:
            pass  # Avoid recording the session capability URL or source paths.

        def _send(self, status: int, content: bytes, kind: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self) -> None:
            host = f"127.0.0.1:{self.server.server_port}"
            if (self.headers.get("Host") != host
                    or self.headers.get("Origin") not in (None, f"http://{host}")
                    or self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none")):
                self._send(403, b"Access denied.", "text/plain; charset=utf-8")
                return
            route = urlsplit(self.path)
            assets = {prefix: (HTML, "text/html"), prefix + "style.css": (STYLE, "text/css"), prefix + "app.js": (SCRIPT, "text/javascript")}
            if route.path in assets and not route.query:
                content, kind = assets[route.path]
                self._send(200, content.encode("utf-8"), kind + "; charset=utf-8")
            elif route.path == prefix + "data":
                try:
                    query = parse_qs(route.query, max_num_fields=1)
                    if set(query) - {"task"} or any(len(values) != 1 for values in query.values()):
                        raise ReviewError("Invalid report request.")
                    selected = query.get("task", [slug])[0]
                    document = report_document(root, selected)
                    self._send(200, json.dumps(document, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except (OSError, ValueError, TypeError, RecursionError):
                    self._send(409, b'{"error":"Cannot inspect this task safely or consistently. Check the task and refresh."}', "application/json; charset=utf-8")
            else:
                self._send(404, b"Not found.", "text/plain; charset=utf-8")

        def _read_only(self) -> None:
            self._send(405, b"This report is read-only.", "text/plain; charset=utf-8")

        do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _read_only

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    server.report_url = f"http://127.0.0.1:{server.server_port}{prefix}"  # type: ignore[attr-defined]
    return server


def serve_report(root: Path, slug: str | None = None, port: int = 0) -> int:
    try:
        server = create_report_server(root, slug, port)
    except (OSError, ValueError) as exc:
        print(display_text(f"Could not start report: {exc}"))
        return 1
    print(f"Read-only report: {server.report_url}", flush=True)  # type: ignore[attr-defined]
    print("Open this local session URL in your browser. Refresh rereads existing records. Press Ctrl+C to stop.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
