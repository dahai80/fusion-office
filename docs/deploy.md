---
doc_id: fusion-office/deploy
product: fusion-office
class: app
entry: developer
doc_type: guide
title: { zh: "office-api 部署与版本一致性", en: "office-api deploy and version parity" }
audience: operator
status: stable
version: 1.1.0
created: 2026-12-14
updated: 2026-12-14
owner: "@dahai"
source_of_truth:
  - scripts/check_deploy.py
  - services/office-api/src/office_api/main.py
---

# office-api deploy and version parity

## Why

2026-12-14 incident: both VPS office-api instances predates the
`/v1/templates` masters channel. Consumers (fusion-site smart-office export)
silently degraded to plain unbranded decks — no error anywhere. Stale prod
must be detectable with one command.

## Deploy identity

`GET /healthz` returns `deploy_id` — the deployed git SHA:

1. `FUSION_OFFICE_DEPLOY_ID` env (checked first), else
2. `FUSION_OFFICE_DEPLOY_ID_FILE` explicit stamp path, else
3. `DEPLOY_ID` at the checkout root (`/opt/fusion-office/DEPLOY_ID`), found from either a source checkout or a wheel installed under `/opt/fusion-office/.venv`, else
4. `"dev"` (local checkout — honest, not a fake version).

## Deploy steps (VPS)

```bash
# 1. sync source (never --delete on /opt/fusion-*; templates/ ships with it)
rsync -a services/office-api/src/office_api/*.py <host>:/tmp/office_api_new/
rsync -a templates/ <host>:/tmp/office_templates_new/
ssh <host> 'sudo rsync -a /tmp/office_api_new/ /opt/fusion-office/services/office-api/src/office_api/ \
    && sudo mkdir -p /opt/fusion-office/templates \
    && sudo rsync -a /tmp/office_templates_new/ /opt/fusion-office/templates/'

# 2. install the complete declared service dependency set (mandatory).
# The office package is installed non-editable; only updating individual Python
# files leaves dependencies such as fastmcp and fusion-contracts stale or absent.
ssh <host> 'sudo /opt/fusion-office/.venv/bin/python -m pip install \
    --index-url https://pypi.org/simple /opt/fusion-office/services/office-api'

# 3. configure deck caller signing (shared with the trusted site/BFF only)
# The key file is the single source of truth: it holds the KEY=VALUE line
# systemd's EnvironmentFile consumes, and it is created in one step without
# printing the value. Do not write a bare openssl secret into the file.
ssh <host> 'sudo mkdir -p /etc/fusion-office && \
    sudo sh -c "grep -q FUSION_OFFICE_IDENTITY_HMAC_KEY \
      /etc/fusion-office/identity-hmac-key 2>/dev/null || \
      (umask 077; echo FUSION_OFFICE_IDENTITY_HMAC_KEY=\$(openssl rand -base64 48) \
      > /etc/fusion-office/identity-hmac-key)"'
# Put this in /etc/systemd/system/fusion-office-api.service.d/identity.conf:
# [Service]
# EnvironmentFile=/etc/fusion-office/identity-hmac-key
# The same key signs both X-Fusion-Caller and the 300-second deck artifact blob
# URLs. Keep the EnvironmentFile root-readable only; never copy it to browser
# configuration, application bundles, logs, or DEPLOY_ID.

# 4. stamp the deployed SHA (mandatory, not optional)
printf "$(git rev-parse --short HEAD)" > /tmp/DEPLOY_ID
scp /tmp/DEPLOY_ID <host>:/tmp/
ssh <host> 'sudo cp /tmp/DEPLOY_ID /opt/fusion-office/DEPLOY_ID \
    && sudo systemctl daemon-reload && sudo systemctl restart fusion-office-api'

# 5. verify identity + parity (fails on drift)
python3 scripts/check_deploy.py
```

## Monitor

- `curl http://127.0.0.1:11492/healthz` — must report the SHA you deployed.
- `python3 scripts/check_deploy.py` — compares both VPS against local HEAD;
  exit 1 on drift or on an instance too old to report `deploy_id`.
- Periodic probe (no human in the loop): run the check on a schedule and let
  the non-zero exit page you, e.g. every 10 minutes in crontab:

  ```cron
  */10 * * * * cd /path/to/fusion-office && python3 scripts/check_deploy.py >> /var/log/check_deploy.log 2>&1
  ```

  or keep a long-running probe that exits 1 at the first drift
  (`python3 scripts/check_deploy.py --loop 600`) under a service manager
  that alerts on failure.
- Hosts default to the two production VPS; override with
  `FUSION_OFFICE_DEPLOY_HOSTS="hostA hostB"`.
- office-api logs a WARNING at startup when it comes up without a stamp
  (`deploy_id` = `dev`) — a green service with that warning is an
  incomplete deploy.

## Rule

Any deploy that does not stamp `DEPLOY_ID` is incomplete. A green service
without a matching `deploy_id` counts as drifted.
