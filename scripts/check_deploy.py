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
import time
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
    parser.add_argument(
        "--loop",
        type=int,
        default=0,
        metavar="SECONDS",
        help="re-check every SECONDS instead of one shot; exits 1 on the first drift "
        "(wire it to a cron job or a service manager so drift alerts without a human)",
    )
    args = parser.parse_args()

    hosts = os.environ.get("FUSION_OFFICE_DEPLOY_HOSTS", "").split() or DEFAULT_HOSTS
    while True:
        expected = args.expect or local_head()
        print(f"expected deploy_id: {expected}", flush=True)
        drift = False
        for host in hosts:
            got = fetch_deploy_id(host)
            if got is None:
                print(f"  {host}: UNREACHABLE or no deploy_id (office-api too old to report one)", flush=True)
                drift = True
            elif got != expected:
                print(f"  {host}: DRIFT deploy_id={got} != {expected}", flush=True)
                drift = True
            else:
                print(f"  {host}: ok deploy_id={got}", flush=True)
        if drift:
            print("DEPLOY DRIFT DETECTED - upgrade the drifted hosts and stamp DEPLOY_ID", flush=True)
            return 1
        print("all hosts match", flush=True)
        if args.loop <= 0:
            return 0
        time.sleep(args.loop)


if __name__ == "__main__":
    sys.exit(main())
