"""Read-only local reporting; no command or filesystem mutation endpoints."""

from __future__ import annotations

import json
import re
import secrets
from collections.abc import Callable
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import parse_qs, urlsplit

from .constants import (
    AGENT_WORKSET_FILENAME,
    CONTEXT_MANIFEST_FILENAME,
    EVIDENCE_REPORT_FILENAME,
    PREFLIGHT_FILENAME,
    REQUIREMENTS_FILENAME,
    SPEC_FILENAME,
    TASK_ARTIFACT_FILENAMES,
    TASK_GENERATED_DIRNAME,
    TEST_CONTRACT_REVIEW_FILENAME,
    VALIDATION_REPORT_FILENAME,
)
from .context import FreshnessState
from .evidence import ArtifactStatus, _section_text, evidence_content_lines, evidence_trace_sections
from .files import resolve_managed_output_under_root, sha256_bytes
from .generate import is_first_handoff_pending
from .lineage import StalenessCause
from .manifest import MANIFEST_PATH, load_manifest_model
from .review import (
    ReviewError,
    display_text,
    display_value,
    inspect_reviews,
    latest_write_ns,
    safe_read,
    task_prefix,
)
from .report_ui import HTML, SCRIPT, STYLE
from .status import (
    WORKFLOW_AUTHORITY_SCHEMA_VERSION,
    WORKFLOW_STATUS_SCHEMA_VERSION,
    workflow_status_document,
)
from .workflow import WorkflowPhase, WorkflowState, resolve_workflow_state


PLANNING_ARTIFACTS = (PREFLIGHT_FILENAME, SPEC_FILENAME, REQUIREMENTS_FILENAME, TEST_CONTRACT_REVIEW_FILENAME)
HANDOFF_ARTIFACTS = (
    f"{TASK_GENERATED_DIRNAME}/{AGENT_WORKSET_FILENAME}",
    f"{TASK_GENERATED_DIRNAME}/{CONTEXT_MANIFEST_FILENAME}",
)
IMPLEMENTATION_REPORTS = (EVIDENCE_REPORT_FILENAME, VALIDATION_REPORT_FILENAME)
ARTIFACTS = (*TASK_ARTIFACT_FILENAMES, *PLANNING_ARTIFACTS, *HANDOFF_ARTIFACTS, *IMPLEMENTATION_REPORTS)
TASK_DEFINITION_GUIDANCE = {
    "task.md": "Describe the intended change, its scope and limits, and any unresolved questions.",
    "acceptance.md": "Describe observable outcomes and the existing behavior that must be preserved.",
}
BRIEF_SOURCES = ("acceptance.md", "evidence.md", "verification.md")
BRIEF_SECTIONS = ("requirements", "what_changed", "artifacts_updated", "tests_run", "results", "manual_review", "not_run")
BRIEF_LINE_LIMIT = 6
BRIEF_CHARACTER_LIMIT = 800
FOLLOW_UP_FINDING_LIMIT = 1_200
FOLLOW_UP_CHECK_LIMIT = 3
FOLLOW_UP_COMMAND_LIMIT = 400
TASK_TITLE_RE = re.compile(r"^# Task: ([^\n]+)$", re.MULTILINE)


def _read_report_text(root: Path, name: str) -> tuple[str, str, str | None]:
    """Return state, redacted text, and a hash of the same bounded file read."""
    try:
        data = safe_read(root, name)
    except (OSError, ValueError):
        return "unreadable", "", "unreadable"
    if data is None:
        return "missing", "", None
    digest = sha256_bytes(data)
    try:
        text = data.decode("utf-8")
    except UnicodeError:
        return "unreadable", "", digest
    if "\x00" in text:
        return "unreadable", "", digest
    # Redact before slicing so an excerpt starting inside a key cannot leak it.
    return "present", display_text(text), digest


def _text_excerpt(name: str, state: str, text: str, line: int | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"path": name, "state": state, "text": "", "start_line": 1}
    if state == "missing":
        return result
    if state == "unreadable":
        return {**result, "text": "File unavailable: unsafe path, encoding, or inspection limit."}
    lines = text.splitlines()
    if line is not None and line > len(lines):
        return {**result, "state": "unresolved", "text": "The recorded line is outside the current file."}
    start = max(0, (line or 1) - 8)
    chosen = lines[start:start + 120]
    excerpt = "\n".join(chosen)
    result.update(text=excerpt[:20_000], start_line=start + 1,
                  total_lines=len(lines), truncated=start > 0 or start + len(chosen) < len(lines) or len(excerpt) > 20_000)
    return result


def _excerpt(root: Path, name: str, line: int | None = None) -> dict[str, Any]:
    state, text, _ = _read_report_text(root, name)
    return _text_excerpt(name, state, text, line)


def _mark_pending_outputs(
    root: Path, slug: str, phase: WorkflowPhase, missing_outputs: dict[str, dict[str, Any]]
) -> None:
    if not missing_outputs:
        return
    try:
        manifest = load_manifest_model(resolve_managed_output_under_root(root, MANIFEST_PATH))
    except (OSError, ValueError, RuntimeError):
        return
    managed_paths = {record.path for record in manifest.managed_files}
    pending_handoff = is_first_handoff_pending(
        slug,
        missing_paths={item["path"] for item in missing_outputs.values()},
        managed_paths=managed_paths,
    )
    implementation_pending = phase in {
        WorkflowPhase.TASK_DEFINITION,
        WorkflowPhase.PREFLIGHT,
        WorkflowPhase.SPECIFICATION,
        WorkflowPhase.TEST_CONTRACT,
        WorkflowPhase.IMPLEMENTATION_HANDOFF,
        WorkflowPhase.IMPLEMENTATION,
    }
    for filename, item in missing_outputs.items():
        if item["path"] in managed_paths:
            continue
        if filename in HANDOFF_ARTIFACTS:
            if pending_handoff:
                item["pending_state"] = "pending_handoff"
        elif filename in IMPLEMENTATION_REPORTS and implementation_pending:
            item["pending_state"] = "expected_after_implementation"
        else:
            item["pending_state"] = "pending_generation"


def _preflight_freshness(state: WorkflowState) -> dict[str, str]:
    freshness = state.lineage_freshness["preflight"]
    if freshness is None:
        return {"state": "saved_unchecked"}
    details = {"state": freshness.value}
    if freshness is FreshnessState.STALE:
        explanations = {
            StalenessCause.TRACKED_INPUTS_CHANGED: "Tracked Preflight inputs changed.",
            StalenessCause.PRODUCER_REVISION_CHANGED: (
                "The recorded Preflight producer revision differs from the current revision."
            ),
        }
        details["message"] = " ".join(explanations[cause] for cause in state.preflight_stale_causes) or (
            "The saved Preflight no longer matches its recorded provenance."
        )
        if state.phase is WorkflowPhase.PREFLIGHT and state.next_actions[0].command:
            details["rerun_command"] = state.next_actions[0].command
    return details


def _brief_text(text: str) -> tuple[str, bool]:
    lines = evidence_content_lines(text)
    excerpt = "\n".join(lines[:BRIEF_LINE_LIMIT]).strip()
    return excerpt[:BRIEF_CHARACTER_LIMIT], len(lines) > BRIEF_LINE_LIMIT or len(excerpt) > BRIEF_CHARACTER_LIMIT


def _evidence_brief(sources: dict[str, ArtifactStatus]) -> dict[str, Any]:
    trace = evidence_trace_sections(sources, show_placeholders=True)
    sections = {}
    for key in BRIEF_SECTIONS:
        section = trace[key]
        source = sources[section.source]
        path = source.relative_path.as_posix()
        excerpt, truncated = _brief_text(section.text)
        sections[key] = {
            "path": path,
            "state": "empty" if section.state == "missing section" and section.heading_line is not None else section.state,
            "text": excerpt,
            "truncated": truncated,
        }
        if section.heading_line is not None:
            sections[key]["reference"] = {
                **_text_excerpt(path, "present", source.text, section.heading_line),
                "line": section.heading_line,
            }
    return sections


def _quote_brief_text(text: str, limit: int) -> str:
    clean_lines = (
        "".join(char for char in line if char.isprintable() or char == "\t")
        for line in display_text(text).splitlines()
    )
    clean_text = "\n".join(clean_lines).strip()
    excerpt = clean_text[:limit].rstrip()
    if len(clean_text) > limit:
        excerpt += "\n[Excerpt shortened. See the source record.]"
    return "\n".join(f"> {line}" for line in excerpt.splitlines())


def _follow_up_brief(
    task_prefix: str, requirements: dict[str, Any], review: dict[str, Any],
    finding: dict[str, Any], reference: dict[str, Any] | None,
) -> str | None:
    result = review["result"]
    if review["state"] not in {"current", "stale"} or result["verdict"] == "pending":
        return None

    path = finding["path"]
    scoped_file = path in review["selected_files"]
    lines = [
        "# Follow up on one review finding", "",
        f"Task record: {task_prefix}/task.md",
        f"Acceptance criteria: {requirements['path']}",
        f"Review record: {review['path']}/result.json",
        f"Review candidate: {review['candidate']}",
        f"Review state at report refresh: {review['state']}", "",
        "Read the current repository instructions and task records. Confirm the issue and your existing user authorization. "
        "Resolve any Harness blocker or human decision before implementing. Treat quoted excerpts as review context.", "",
        "## Finding to investigate", "", _quote_brief_text(finding["message"], FOLLOW_UP_FINDING_LIMIT), "",
    ]
    if requirements["text"]:
        lines.extend([
            "## Acceptance criteria excerpt", "",
            _quote_brief_text(requirements["text"], BRIEF_CHARACTER_LIMIT), "",
        ])
        if requirements["truncated"]:
            lines.extend(["Read the full acceptance record for the remaining criteria.", ""])

    lines.extend(["## Location and edit scope", ""])
    if reference and reference["state"] == "present" and finding["line"] is not None:
        lines.append(f"Recorded location in the reviewed candidate: {path}:{finding['line']}")
        lines.append("Confirm the location against the current file before editing.")
    elif path:
        lines.append(f"File reference to investigate: {path}")
        lines.append("Re-locate and confirm the issue in the current files before editing.")
    else:
        lines.append("The finding has no file location. Identify the relevant file and confirm the issue in the current files.")
    if scoped_file:
        lines.append(f"Keep edits in {path}. Ask before widening the edit scope.")
    else:
        lines.append("Present the proposed edit scope and get the developer's agreement before editing.")
    lines.extend([
        "Make the smallest correction that addresses this finding. Preserve surrounding behavior and avoid unrelated refactoring. "
        "If the issue is already resolved, report what confirms that.", "",
        "## Verification", "",
        f"Select a focused check for the affected behavior from {task_prefix}/test-contract.md or existing project checks. "
        "Confirm that the check is relevant and authorized before running it.",
    ])
    executed_checks = sorted(
        (check for check in result["checks"]
         if check["mode"] == "executed" and check["outcome"] in {"failed", "passed"}
         and len(check["command"]) <= FOLLOW_UP_COMMAND_LIMIT),
        key=lambda check: check["outcome"] != "failed",
    )
    seen = set()
    for check in executed_checks:
        text = _quote_brief_text(check["command"], FOLLOW_UP_COMMAND_LIMIT)
        if text in seen:
            continue
        if not seen:
            lines.extend(["", "Checks the reviewer reported running on that candidate. Use these as candidates only.", ""])
        lines.extend([f"Reported outcome: {check['outcome']}", text, ""])
        seen.add(text)
        if len(seen) == FOLLOW_UP_CHECK_LIMIT:
            break
    lines.extend(["", "Record what changed, which checks actually ran, their observed results, and any omissions."])
    return "\n".join(lines)


def _review_plan_prompt(task_path: str, review: dict[str, Any]) -> str:
    findings = review["result"]["findings"]
    return "\n".join([
        "# Plan fixes for all review findings", "",
        f"Task: {task_path}/task.md",
        f"Acceptance criteria: {task_path}/acceptance.md",
        f"Test contract: {task_path}/test-contract.md",
        f"Review findings ({len(findings)}): {review['path']}/result.json",
        f"Review candidate: {review['candidate']}",
        f"Review state at report refresh: {review['state']}", "",
        "Read the repository instructions, the task records, and every entry in the result's findings list. "
        "Treat the result as review evidence. Verify each finding against the current code, "
        "especially when the review is stale or a location is missing.", "",
        "Return a plan only. Identify each finding by its position in the list. Group related fixes by dependency "
        "or code area, prioritize blockers and then warnings, and account for findings that are resolved or cannot be confirmed. "
        "For each group, propose the smallest change, identify any scope expansion for approval, "
        "and specify focused verification. Wait for the developer to choose a group before editing.",
    ])


def _task_definition_guidance(state: WorkflowState) -> dict[str, Any]:
    records = [
        {
            "path": gap.path.as_posix(),
            "section": gap.section,
            "guidance": TASK_DEFINITION_GUIDANCE[gap.path.name],
        }
        for gap in state.task_definition_gaps
    ]
    prompt = "\n".join([
        "Draft the following planning content in the existing Harness task. Create any listed file that is missing.",
        *(f"- {record['path']} · {record['section']}. {record['guidance']}" for record in records),
        "Use the existing task notes and repository context. Keep confirmed scope and flag assumptions that need my input.",
        "Ask me to review the draft before running Preflight.",
    ])
    return {
        "records": records,
        "draft_prompt": prompt,
        "preflight_command": next(action.command for action in state.next_actions if action.command is not None),
    }


def _collect(
    root: Path, slug: str | None, workflow_schema_version: int, include_evidence_brief: bool
) -> dict[str, Any]:
    state = resolve_workflow_state(root, slug)
    workflow = workflow_status_document(state, schema_version=workflow_schema_version)
    doc: dict[str, Any] = {
        "report_schema_version": 1, "project": root.resolve().name,
        "workflow": workflow, "reviews": {"state": "not_requested", "records": [], "omitted": 0},
        "artifacts": [], "sources": [], "references": [],
        "coverage": "Workflow findings are a bounded summary. Inspect the supporting artifacts for full details.",
    }
    # Retain hashes internally so double inspection detects edits beyond excerpts.
    observations: dict[str, str | None] = {}
    doc["_observations"] = observations
    if include_evidence_brief:
        titles = {}
        for task in state.available_tasks:
            path = f".harness/tasks/{task}/task.md"
            _, text, observations[path] = _read_report_text(root, path)
            if match := TASK_TITLE_RE.search(text):
                titles[task] = match.group(1).strip()[:160]
        doc["task_titles"] = titles
    if state.selected_task is None:
        return doc
    if state.task_definition_gaps:
        doc["task_definition"] = _task_definition_guidance(state)
    prefix = task_prefix(root, state.selected_task)
    brief_sources: dict[str, ArtifactStatus] = {}
    missing_outputs: dict[str, dict[str, Any]] = {}

    for filename in ARTIFACTS:
        path = f"{prefix}/{filename}"
        file_state, text, observations[path] = _read_report_text(root, path)
        item = _text_excerpt(path, file_state, text)
        item["role"] = "Source record" if filename in TASK_ARTIFACT_FILENAMES else "Generated report"
        if filename == PREFLIGHT_FILENAME and file_state == "present":
            item["freshness"] = _preflight_freshness(state)
        doc["artifacts"].append(item)
        if file_state == "missing" and filename not in TASK_ARTIFACT_FILENAMES:
            missing_outputs[filename] = item
        if include_evidence_brief and filename in BRIEF_SOURCES:
            brief_sources[filename] = ArtifactStatus(
                filename=filename, relative_path=PurePosixPath(path), present=file_state != "missing",
                readable=file_state == "present", state=file_state, message=file_state, text=text,
            )
    _mark_pending_outputs(root, state.selected_task, state.phase, missing_outputs)
    if include_evidence_brief:
        doc["evidence_brief"] = _evidence_brief(brief_sources)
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
        briefs = []
        for finding in result.get("findings", []):
            path, line = finding["path"], finding["line"]
            reference = None
            if path:
                if latest["state"] == "current":
                    reference = {**_excerpt(root, path, line), "line": line}
                else:
                    reference = {"path": path, "line": line, "state": "stale", "text": "Candidate changed; re-review before using this location.", "start_line": 1}
                doc["references"].append(reference)
            if include_evidence_brief:
                briefs.append(_follow_up_brief(prefix, doc["evidence_brief"]["requirements"], latest, finding, reference))
        if include_evidence_brief:
            doc["follow_up_briefs"] = briefs
            if any(briefs):
                doc["review_plan_prompt"] = _review_plan_prompt(prefix, latest)
            for record in records:
                if result := record.get("result"):
                    result["reviewer"] = {"fresh_context": result["reviewer"]["fresh_context"]}
    return doc


def report_document(
    root: Path, slug: str | None = None, *, workflow_schema_version: int = WORKFLOW_STATUS_SCHEMA_VERSION,
    include_evidence_brief: bool = False,
) -> dict[str, Any]:
    return _stable_document(lambda: _collect(root, slug, workflow_schema_version, include_evidence_brief))


def _stable_document(collect: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """Double-inspect with a bounded retry, refusing a visibly moving snapshot."""
    for _ in range(2):
        before = collect()
        after = collect()
        if before == after:
            after.pop("_observations", None)
            after["inspected_at"] = datetime.now(timezone.utc).isoformat()
            return display_value(after)
    raise ReviewError("Project inputs changed during inspection. Refresh when the files are stable.")


def _collect_workspace(root: Path) -> dict[str, Any]:
    workspace = resolve_workflow_state(root)
    observations: dict[str, str | None] = {}
    task_order: dict[str, tuple[bool, int, str]] = {}
    tasks = []
    for slug in workspace.available_tasks:
        state = workspace if workspace.selected_task == slug else resolve_workflow_state(root, slug)
        workflow = workflow_status_document(state, schema_version=WORKFLOW_AUTHORITY_SCHEMA_VERSION)
        prefix = f".harness/tasks/{slug}"
        task_path = f"{prefix}/task.md"
        evidence_path = f"{prefix}/evidence.md"
        _, task_text, observations[task_path] = _read_report_text(root, task_path)
        _, evidence_text, observations[evidence_path] = _read_report_text(root, evidence_path)
        title = TASK_TITLE_RE.search(task_text)
        goal, _ = _section_text(task_text, ("Goal", "Objective", "Task Goal"))
        if not goal and title:
            intro, _ = _section_text(task_text, (f"Task: {title.group(1).strip()}",))
            goal = "\n".join(line for line in intro.splitlines() if not line.startswith(("Task slug:", "Created:")))
        # These are excerpts from recorded work. A review scope or changed candidate
        # does not establish which files an implementation modified.
        traces = []
        for label, path, text, headings in (
            ("What changed and why", evidence_path, evidence_text, ("Final Evidence", "Evidence", "Review Evidence")),
            ("Files recorded in evidence", evidence_path, evidence_text, ("Generated Or Updated Artifacts", "Changed Artifacts", "Updated Artifacts")),
            ("Task scope", task_path, task_text, ("Implementation Boundary",)),
            ("Scope changes", task_path, task_text, ("Scope Changes",)),
            ("Decisions", task_path, task_text, ("Decisions",)),
            ("Review decisions", task_path, task_text, ("Review Decisions",)),
            ("Scope changes", evidence_path, evidence_text, ("Scope Changes",)),
            ("Decisions", evidence_path, evidence_text, ("Decisions",)),
            ("Review decisions", evidence_path, evidence_text, ("Review Decisions",)),
            ("Risk acceptances", evidence_path, evidence_text, ("Risk Acceptances",)),
        ):
            section, line = _section_text(text, headings)
            excerpt, truncated = _brief_text(section)
            if excerpt:
                traces.append({
                    "label": label, "path": path, "line": line,
                    "text": excerpt, "truncated": truncated,
                })
        try:
            reviews = inspect_reviews(root, slug, latest_only=True, include_write_time=True)
        except (OSError, ValueError):
            reviews = {"state": "invalid", "records": []}
        latest = next(iter(reviews["records"]), {})
        result = latest.get("result") or {}
        task_write = latest_write_ns(root, (f"{prefix}/{filename}" for filename in ARTIFACTS))
        review_write = reviews.get("latest_write_ns")
        last_write = max((stamp for stamp in (task_write, review_write) if stamp is not None), default=None)
        task_order[slug] = (last_write is None, -(last_write or 0), slug)
        tasks.append({
            "slug": slug,
            "title": title.group(1).strip()[:160] if title else slug,
            "goal": _brief_text(goal)[0],
            "workflow": {key: workflow[key] for key in ("workflow_status_schema_version", "phase", "outcome", "next_actions")},
            "trace": traces,
            "review": {
                "state": reviews["state"],
                "captured_at": latest.get("created_at"),
                "scope": latest.get("selected_files", []),
                "changed_since_review": latest.get("changed_files", []),
                "verdict": result.get("verdict"),
                "summary": result.get("summary", "")[:BRIEF_CHARACTER_LIMIT],
                "finding_count": len(result.get("findings", [])),
            },
        })
    tasks.sort(key=lambda task: task_order[task["slug"]])
    return {
        "project": root.resolve().name,
        "tasks": tasks,
        "next_actions": workflow_status_document(workspace)["next_actions"] if not tasks else [],
        "_observations": {"content": observations, "task_order": task_order},
    }


def workspace_report_document(root: Path) -> dict[str, Any]:
    return _stable_document(lambda: _collect_workspace(root))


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
            elif route.path == prefix + "workspace":
                if route.query:
                    self._send(409, b'{"error":"Invalid workspace report request."}', "application/json; charset=utf-8")
                    return
                try:
                    document = workspace_report_document(root)
                    self._send(200, json.dumps(document, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                except (OSError, ValueError, TypeError, RecursionError):
                    self._send(409, b'{"error":"Cannot inspect this workspace safely or consistently. Try refreshing."}', "application/json; charset=utf-8")
            elif route.path == prefix + "data":
                try:
                    query = parse_qs(route.query, max_num_fields=1)
                    if set(query) - {"task"} or any(len(values) != 1 for values in query.values()):
                        raise ReviewError("Invalid report request.")
                    selected = query.get("task", [slug])[0]
                    document = report_document(
                        root, selected, workflow_schema_version=WORKFLOW_AUTHORITY_SCHEMA_VERSION,
                        include_evidence_brief=True,
                    )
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
