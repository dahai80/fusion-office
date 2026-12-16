---
doc_id: fusion-office/testing/deploy-identity-wheel
product: fusion-office
class: app
entry: developer
doc_type: guide
title: { zh: "wheel 部署身份 TDD 证据", en: "wheel deploy identity TDD evidence" }
audience: developer
status: stable
version: 1.0.0
created: 2026-12-16
updated: 2026-12-16
owner: "@dahai"
source_of_truth:
  - services/office-api/tests/test_http.py
  - services/office-api/src/office_api/main.py
---

# Wheel deploy identity TDD evidence

## Journey

As an operator, I want a non-editable wheel deployment to report its stamped git SHA so production drift cannot hide behind `deploy_id=dev`.

## RED

Command:

```bash
python -m pytest tests/test_http.py -k deploy_id -q --no-cov
```

Result before the fix: 2 passed, 2 failed. The wheel-layout and explicit-path reproducers returned `dev`; the source-layout control passed. Checkpoint `e84c403` records the RED tests.

An initial path implementation still failed the wheel-layout reproducer because the `.venv` parent index was reversed. Correcting that index made all four focused tests pass; no RED result was relabeled as GREEN.

## GREEN

The implementation locates `DEPLOY_ID` relative to `.venv` for wheel installs, preserves the source-checkout lookup, and supports `FUSION_OFFICE_DEPLOY_ID_FILE`. The runbook installs all declared dependencies before restart.

| Guarantee | Test | Result |
|---|---|---|
| Wheel install finds checkout-root stamp | `test_deploy_id_from_wheel_install_stamp` | PASS |
| Source checkout behavior is preserved | `test_deploy_id_from_source_checkout_stamp` | PASS |
| Explicit stamp path works outside either layout | `test_deploy_id_from_explicit_stamp_path` | PASS |
| Environment identity retains precedence | `test_healthz_deploy_id_from_env` | PASS |
| Existing service behavior remains intact | `python -m pytest tests -q` | 401 PASS |
| Static lint is clean | `ruff check src tests` | PASS |

No coverage percentage was collected because this service does not configure a coverage gate. Whole-repository `ruff format --check` reports unrelated historical formatting across many untouched files; only the new implementation and test ranges were formatted, avoiding unrelated churn.

Production verification is tracked separately and is not implied by this test report.
