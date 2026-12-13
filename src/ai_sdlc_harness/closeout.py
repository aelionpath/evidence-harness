"""Revision and Markdown conventions for developer-reported closeout."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping

from .constants import TASK_ARTIFACT_FILENAMES
from .files import sha256_bytes


DEVELOPER_RESULT_RE = re.compile(
    r"^- Developer-reported (passed|failed|skipped): (.+) \(task revision `([a-f0-9]{64})`\)\.$"
)
_DECISION_RE = re.compile(
    r"^- Developer decision: (accepted|changes requested) \(task revision `([a-f0-9]{64})`\)\.$"
)
_SECTION_RE = re.compile(r"^#{1,2}\s+")
_VERIFICATION_STAMP_RE = re.compile(r"\A# Evidence Report\r?\n<!-- Verification SHA-256: ([a-f0-9]{64}) -->\r?\n")


def _split_review_decisions(text: str) -> tuple[str, list[str]]:
    task_lines = []
    decision_lines = []
    in_decisions = False
    for line in text.splitlines():
        if _SECTION_RE.match(line.strip()):
            in_decisions = line.strip().casefold() == "## review decisions"
            if in_decisions:
                continue
        (decision_lines if in_decisions else task_lines).append(line)
    return "\n".join(task_lines).rstrip(), decision_lines


def task_revision(slug: str, sources: Mapping[str, str]) -> str:
    """Fingerprint task intent and implementation evidence independently of closeout edits."""
    task, _ = _split_review_decisions(sources["task.md"])
    inputs = [
        (filename, task if filename == "task.md" else sources[filename].replace("\r\n", "\n"))
        for filename in TASK_ARTIFACT_FILENAMES
        if filename != "verification.md"
    ]
    return sha256_bytes(json.dumps([slug, inputs], ensure_ascii=False).encode("utf-8"))


def closeout_decision_warning(task: str, revision: str) -> str | None:
    """Apply revision checks to explicit closeout decisions and leave legacy notes intact."""
    _, lines = _split_review_decisions(task)
    for line in reversed(lines):
        match = _DECISION_RE.fullmatch(line.strip())
        if match:
            decision, recorded_revision = match.groups()
            if recorded_revision != revision:
                return "the recorded developer decision applies to an earlier task revision. Confirm the current change."
            if decision == "changes requested":
                return "the developer requested changes. Review the recorded decision before completing the task."
            return None
    return None


def verification_hash(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return sha256_bytes(normalized.encode("utf-8"))


def evidence_verification_stale(report: str, verification: str) -> bool:
    """Check the source marker on evidence reports that record it."""
    match = _VERIFICATION_STAMP_RE.match(report)
    return match is not None and match[1] != verification_hash(verification)
