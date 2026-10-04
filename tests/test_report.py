from __future__ import annotations

import http.client
import json
import threading
from urllib.parse import urlsplit

import pytest

import ai_sdlc_harness.report as report
from ai_sdlc_harness.cli import main
from ai_sdlc_harness.init import init_project
from ai_sdlc_harness.review import ReviewError, inspect_reviews, prepare_review
from ai_sdlc_harness.task import start_task


@pytest.fixture
def project(tmp_path):
    assert init_project(tmp_path)[0] == 0
    assert start_task(tmp_path, "Example")[0] == 0
    (tmp_path / "app.py").write_text('password = "private-value"\n# <script>alert(1)</script>\nreturn_value = 42\n', encoding="utf-8")
    assert prepare_review(tmp_path, "example", ["app.py"])[0] == 0
    latest = inspect_reviews(tmp_path, "example")["records"][0]
    path = tmp_path / latest["path"] / "result.json"
    result = json.loads(path.read_text(encoding="utf-8"))
    result.update(verdict="changes_requested", summary="Check the return value.")
    result["reviewer"]["name"] = "Declared reviewer"
    result["findings"] = [{"severity": "warning", "message": "Inspect the return value", "path": "app.py", "line": 3}]
    result["checks"] = [
        {"command": "pytest", "mode": "reviewed", "outcome": "passed", "observation": "Read the implementer log; did not rerun."},
        {"command": "integration tests", "mode": "not_run", "outcome": "skipped", "observation": "No test service available."},
    ]
    path.write_text(json.dumps(result), encoding="utf-8")
    return tmp_path


def snapshot(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_report_is_read_only_redacts_and_resolves_scoped_code(project):
    before = snapshot(project)
    doc = report.report_document(project, "example")
    assert snapshot(project) == before
    assert doc["reviews"]["state"] == "current"
    assert doc["references"][0]["line"] == 3
    assert doc["references"][0]["state"] == "present"
    assert "private-value" not in json.dumps(doc)
    assert "[REDACTED]" in doc["sources"][0]["text"]
    assert "<script>alert(1)</script>" in doc["sources"][0]["text"]  # UI renders as text.
    assert [c["mode"] for c in doc["reviews"]["records"][0]["result"]["checks"]] == ["reviewed", "not_run"]
    assert "_observations" not in doc


def test_refresh_detects_edits_without_attaching_old_line_to_new_code(project):
    report.report_document(project, "example")
    (project / "app.py").write_text("# Completely different candidate\n", encoding="utf-8")
    doc = report.report_document(project, "example")
    assert doc["reviews"]["state"] == "stale"
    assert doc["references"][0]["state"] == "stale"
    assert "Completely different" not in doc["references"][0]["text"]
    assert "Completely different" in doc["sources"][0]["text"]


def test_excerpts_are_bounded_and_out_of_range_is_explicit(project):
    (project / "long.py").write_text("line\n" * 200, encoding="utf-8")
    excerpt = report._excerpt(project, "long.py", 80)
    assert excerpt["truncated"] is True
    assert excerpt["start_line"] == 73
    assert len(excerpt["text"].splitlines()) == 120
    assert report._excerpt(project, "long.py", 201)["state"] == "unresolved"


def test_multiline_key_is_redacted_before_excerpt_and_lines_are_preserved(project):
    text = "-----BEGIN " + "PRIVATE KEY-----\n" + "private-body\n" * 20 + "-----END " + "PRIVATE KEY-----\nvisible = 1\n"
    (project / "embedded.txt").write_text(text, encoding="utf-8")
    excerpt = report._excerpt(project, "embedded.txt", 15)
    assert "private-body" not in excerpt["text"]
    assert excerpt["start_line"] == 8
    assert excerpt["total_lines"] == 23
    assert excerpt["text"].splitlines()[-1] == "visible = 1"


def test_moving_snapshot_is_refused(monkeypatch, project):
    calls = []
    def collect(*args):
        calls.append(1)
        return {"version": len(calls)}
    monkeypatch.setattr(report, "_collect", collect)
    with pytest.raises(ReviewError, match="changed"):
        report.report_document(project, "example")
    assert len(calls) == 4


def test_empty_project_is_actionable_and_does_not_initialize(tmp_path):
    doc = report.report_document(tmp_path)
    assert not list(tmp_path.iterdir())
    assert doc["workflow"]["selected_task"] is None
    assert doc["workflow"]["next_actions"]


@pytest.fixture
def server(project):
    server = report.create_report_server(project, "example")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def request(server, suffix="data", *, method="GET", headers=None, path=None):
    url = urlsplit(server.report_url)
    connection = http.client.HTTPConnection(url.hostname, url.port, timeout=10)
    try:
        connection.request(method, path if path is not None else url.path + suffix, headers=headers or {})
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        connection.close()


def test_server_serves_only_local_read_only_views(server, project):
    before = snapshot(project)
    status, headers, body = request(server)
    assert status == 200
    assert json.loads(body)["reviews"]["state"] == "current"
    assert headers["Cache-Control"] == "no-store"
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    assert "Access-Control-Allow-Origin" not in headers
    assert request(server, "")[0] == 200
    assert request(server, "style.css")[0] == 200
    assert request(server, "app.js")[0] == 200
    assert request(server, path="/data")[0] == 404
    assert request(server, "app.py")[0] == 404
    for method in ("POST", "PUT", "PATCH", "DELETE", "OPTIONS"):
        assert request(server, method=method)[0] == 405
    for headers in ({"Host": "attacker.test"}, {"Origin": "https://attacker.test"}, {"Sec-Fetch-Site": "cross-site"}):
        assert request(server, headers=headers)[0] == 403
    assert snapshot(project) == before


@pytest.mark.parametrize("query", ["?file=app.py", "?task=example&task=other", "?task=../../outside"])
def test_invalid_queries_do_not_disclose_files(server, query):
    status, _, body = request(server, "data" + query)
    assert status == 409
    assert "private-value" not in body.decode()


def test_task_switch_and_manual_refresh_read_latest_data(server, project):
    assert start_task(project, "Second task")[0] == 0
    status, _, body = request(server, "data?task=second-task")
    assert status == 200
    assert json.loads(body)["workflow"]["selected_task"] == "second-task"
    assert json.loads(body)["reviews"]["state"] == "not_requested"
    (project / "app.py").write_text("changed", encoding="utf-8")
    assert json.loads(request(server)[2])["reviews"]["state"] == "stale"


def test_cli_report_json_and_port_validation(project, monkeypatch, capsys):
    monkeypatch.chdir(project)
    assert main(["report", "--task", "example", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["report_schema_version"] == 1
    with pytest.raises(SystemExit):
        main(["report", "--port", "65536"])
