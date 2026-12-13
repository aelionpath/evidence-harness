# Minimal Python Project Example

This directory is a minimal example target for trying the Evidence Harness command flow.

It is intentionally small and does not include generated `.harness/` content. The harness creates `.harness/` locally when you run the commands.

This example is useful for validating the artifact workflow, but it does not currently demonstrate a complete before/after code change, executable application behavior, or a full project test suite.

## Try The Harness Flow

From this example directory, run:

```bash
evidence-harness init
evidence-harness task start "Add validation for negative numbers"
evidence-harness status --task add-validation-for-negative-numbers
```

Fill in the planned checks in `test-contract.md` and follow `status` through preflight, specification, test-contract review, and generation. Leave the initial `verification.md` and `evidence.md` templates in place during planning. For this README-only example, you can describe a manual check of the rendered README and its command sequence, then record what you observed after performing it.

After implementation or evidence updates, follow `status` to refresh any stale planning reports or regenerate the handoff. Then run these commands from this example directory:

```bash
evidence-harness evidence --task add-validation-for-negative-numbers
evidence-harness validate --task add-validation-for-negative-numbers
evidence-harness status --task add-validation-for-negative-numbers
evidence-harness verify
```

## Current Scope

This example is intentionally minimal. It is meant to show the harness workflow and generated artifacts, not to prove application correctness.

The harness does not call AI models, generate application code, generate tests, run tests, scan security, validate compliance, approve work, or determine release readiness.

A fuller executable example can be added later.
