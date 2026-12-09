# Write-through mirror (W3 of the consolidation plan): markdown sources from
# the write endpoints are pushed into artifacts-engine as the single
# source-of-truth, keyed by content sha (idempotent replay dedupes retries).
# Mirror failure never fails the main path - it logs and degrades.

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request

from starlette.concurrency import run_in_threadpool

log = logging.getLogger("office_api.mirror")

MIRROR_ENABLED = os.environ.get("FUSION_OFFICE_API_MIRROR_ENABLED", "true").lower() == "true"
ARTIFACTS_URL = os.environ.get("FUSION_OFFICE_API_ARTIFACTS_URL", "http://127.0.0.1:11451")
API_KEY = os.environ.get("FUSION_OFFICE_API_ARTIFACTS_API_KEY", "") or os.environ.get(
    "FUSION_ARTIFACTS_API_KEY", ""
)
MIRROR_TIMEOUT_S = float(os.environ.get("FUSION_OFFICE_API_MIRROR_TIMEOUT", "5"))


def post_json(payload: dict) -> dict:
    body = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if API_KEY:
        headers["X-API-Key"] = API_KEY
    request = urllib.request.Request(ARTIFACTS_URL + "/", data=body, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=MIRROR_TIMEOUT_S) as response:
        return json.loads(response.read().decode("utf-8"))


def _rpc(method: str, params: dict) -> dict:
    result = post_json({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    if "error" in result:
        raise RuntimeError(f"artifacts-engine error: {result['error']}")
    return result["result"]


async def mirror_write(
    markdown: str,
    office_format: str,
    doc_sha256: str,
    filename: str,
    tenant_id: str,
    caller_user_id: str,
) -> str | None:
    if not MIRROR_ENABLED:
        return None
    session_id = f"office-api:{tenant_id or 'local'}"
    params = {
        "session_id": session_id,
        "name": filename,
        "type": "markdown",
        "kind": "document",
        "content": markdown,
        "summary": f"office-api write mirror ({office_format})",
        "change_log": "write-through mirror from office-api",
        "source_module": "office-api",
        "owner_user_id": caller_user_id or None,
        "idempotency_key": f"{office_format}:{doc_sha256}",
        "metadata": {
            "office_format": office_format,
            "doc_sha256": doc_sha256,
            "tenant_id": tenant_id,
            "mirror_source": "office-api",
        },
    }

    def call() -> str:
        result = _rpc("artifact.create", params)
        artifact = result["artifact"]
        log.info(
            "mirrored %s %s -> %s (dedup=%s)",
            office_format,
            filename,
            artifact["id"],
            artifact.get("deduplicated", False),
        )
        return artifact["id"]

    try:
        return await run_in_threadpool(call)
    except (urllib.error.URLError, TimeoutError, RuntimeError, KeyError, OSError) as error:
        # Mirror is best-effort: the write response must not depend on the
        # artifacts-engine being reachable (plan 4.4 / W3 acceptance).
        log.warning("mirror write failed for %s %s: %s", office_format, filename, error)
        return None
