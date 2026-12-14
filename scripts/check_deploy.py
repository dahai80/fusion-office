#!/usr/bin/env python3
# Deploy-drift check (stale-prod prevention): compare each VPS office-api
# deploy_id against the local git HEAD. Exit 1 when any host runs a commit
# that is not local HEAD -- the stale-prod failure mode that hid the
# /v1/templates masters channel (2026-12-14 incident).
#
# Usage:
#   python scripts/check_deploy.py                      # local HEAD vs both hosts
#   python scripts/check_deploy.py --expect <sha>       # compare against a fixed sha
#
# Host list mirrors the deploy runbook (docs/get-started.md deploy section);
# override with FUSION_OFFICE_DEPLOY_HOSTS="hostA hostB".

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.request

DEFAULT_HOSTS = ["tx-sh", "ops@47.82.117.121"]


def local_head() -> str:
    out = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    )
    return out.stdout.strip()


def fetch_deploy_id(host: str) -> str | None:
    # healthz is loopback-only on the VPS; read it over ssh.
    out = subprocess.run(
        ["ssh", host, "curl -s -m 5 http://127.0.0.1:11492/healthz"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if out.returncode != 0:
        return None
    try:
        body = json.loads(out.stdout)
    except json.JSONDecodeError:
        return None
    return body.get("deploy_id")


def main() -> int:
    parser = argparse.ArgumentParser(description="office-api deploy drift check")
    parser.add_argument("--expect", default=None, help="expected deploy_id (default: local git HEAD)")
    args = parser.parse_args()

    expected = args.expect or local_head()
    hosts = os.environ.get("FUSION_OFFICE_DEPLOY_HOSTS", "").split() or DEFAULT_HOSTS

    print(f"expected deploy_id: {expected}")
    drift = False
    for host in hosts:
        got = fetch_deploy_id(host)
        if got is None:
            print(f"  {host}: UNREACHABLE or no deploy_id (office-api too old to report one)")
            drift = True
        elif got != expected:
            print(f"  {host}: DRIFT deploy_id={got} != {expected}")
            drift = True
        else:
            print(f"  {host}: ok deploy_id={got}")
    if drift:
        print("DEPLOY DRIFT DETECTED - upgrade the drifted hosts and stamp DEPLOY_ID")
        return 1
    print("all hosts match")
    return 0


if __name__ == "__main__":
    sys.exit(main())
