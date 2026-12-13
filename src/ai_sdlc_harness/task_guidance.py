"""Guidance for authoring and inspecting task records and handoffs."""

import re

from .constants import AGENT_WORKSET_FILENAME, TASK_GENERATED_DIRNAME


OWNERSHIP_GUIDANCE = (
    "Record new ownership by role. Use developer for implementation and developer-owned checks, "
    "including a manual smoke test or local browser suite when assigned to the developer. "
    "Use reviewer for separate review and requester for decisions owned by the person requesting the work. "
    "Follow the existing approval and delegation rules. Omit personal names from new ownership wording, "
    "including names found in chat, Git config, account metadata, or local paths. "
    "Preserve quoted evidence and reviewer metadata."
)
TEST_CONTRACT_FILENAME = "test-contract.md"
TODO_RE = re.compile(r"\b(?:todo|tbd|fixme)\b", re.IGNORECASE)
_WORKSET_FILENAME = f"{TASK_GENERATED_DIRNAME}/{AGENT_WORKSET_FILENAME}"

# Match whole lines from the shipped template. Worksets indent the copied text.
_LEGACY_TEST_CONTRACT_GUIDANCE = frozenset({
    "TODO: Use this file to record expected checks for the task. The harness does not generate or run tests.",
    "TODO: Capture tests or checks that preserve important current behavior before changing it.",
    "TODO: Capture unit, focused, or integration checks for the intended behavior.",
    "TODO: Identify existing regression coverage near the changed area and any regression tests that should be added or updated.",
    "TODO: Capture invalid inputs, boundaries, error paths, and other edge cases where applicable.",
    "TODO: When relevant, cover malformed or untrusted input, denied or unauthorized paths, misuse or abuse cases, "
    "safe failure, and sensitive-data exposure. Security-specific tests are not required when no material risk surface is affected.",
    "TODO: If an automated test is not practical, record the bounded manual verification approach and why it is acceptable.",
})


def test_contract_plan_text(text: str) -> str:
    """Keep the plan headings and content while omitting template guidance."""
    return "\n".join(
        line for line in text.splitlines()
        if line.strip() not in _LEGACY_TEST_CONTRACT_GUIDANCE
        and not line.lstrip().startswith("> Guidance:")
    )


def has_unresolved_todos(filename: str, text: str) -> bool:
    """Detect markers, allowing exact legacy guidance only in its original context."""
    in_test_contract_excerpt = False
    for line in text.splitlines():
        if filename == _WORKSET_FILENAME and line.startswith(("## ", "### ")):
            in_test_contract_excerpt = line == "### `test_contract`"
        if not TODO_RE.search(line):
            continue
        in_test_contract = filename == TEST_CONTRACT_FILENAME or (
            in_test_contract_excerpt and line.startswith("    ")
        )
        if not in_test_contract or line.strip() not in _LEGACY_TEST_CONTRACT_GUIDANCE:
            return True
    return False
