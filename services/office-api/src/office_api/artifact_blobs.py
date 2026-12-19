import base64
import hashlib
import hmac
import json
import logging
import re
import time
from collections.abc import Callable

from .identity import _identity_key

log = logging.getLogger("office_api.artifact_blobs")

DEFAULT_TOKEN_TTL_S = 300


class ArtifactAccessError(PermissionError):
    def __init__(self, message: str, code: str = "E_ARTIFACT_AUTH") -> None:
        super().__init__(message)
        self.code = code


class ArtifactIntegrityError(RuntimeError):
    pass


def _valid_scope(artifact_id: str, tenant_id: str) -> None:
    if not isinstance(artifact_id, str) or not re.fullmatch(r"[a-f0-9]{32}", artifact_id):
        raise ArtifactAccessError("invalid artifact id")
    if not isinstance(tenant_id, str) or not 0 < len(tenant_id) <= 256:
        raise ArtifactAccessError("invalid artifact tenant")


def _valid_expiry(expires: int, check_current: bool = True) -> int:
    if isinstance(expires, bool) or not isinstance(expires, int):
        raise ArtifactAccessError("invalid artifact expiry")
    if check_current and expires <= int(time.time()):
        raise ArtifactAccessError("artifact credential expired")
    return expires


def _encode_claims(claims: dict) -> str:
    payload = json.dumps(claims, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def _signature(encoded: str) -> str:
    return hmac.new(_identity_key(), encoded.encode("ascii"), hashlib.sha256).hexdigest()


def create_artifact_token(artifact_id: str, tenant_id: str, expires: int | None = None) -> str:
    _valid_scope(artifact_id, tenant_id)
    expiry = _valid_expiry(expires if expires is not None else int(time.time()) + DEFAULT_TOKEN_TTL_S, check_current=False)
    encoded = _encode_claims({"artifact_id": artifact_id, "tenant_id": tenant_id, "exp": expiry})
    return f"{encoded}.{_signature(encoded)}"


def verify_artifact_token(token: str, artifact_id: str, tenant_id: str) -> None:
    _valid_scope(artifact_id, tenant_id)
    try:
        if not isinstance(token, str):
            raise ValueError("token type")
        encoded, supplied = token.split(".", 1)
        if not re.fullmatch(r"[a-f0-9]{64}", supplied) or not hmac.compare_digest(supplied, _signature(encoded)):
            raise ValueError("signature mismatch")
        claims = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        if not isinstance(claims, dict) or set(claims) != {"artifact_id", "tenant_id", "exp"}:
            raise ValueError("claim shape")
        _valid_scope(claims["artifact_id"], claims["tenant_id"])
        _valid_expiry(claims["exp"])
        if claims["artifact_id"] != artifact_id or claims["tenant_id"] != tenant_id:
            raise ValueError("scope mismatch")
    except ArtifactAccessError:
        raise
    except (ValueError, KeyError, TypeError, UnicodeError, json.JSONDecodeError) as error:
        log.warning("artifact token rejected: %s", type(error).__name__)
        raise ArtifactAccessError("invalid artifact token") from error


def signed_artifact_query(artifact_id: str, tenant_id: str, expires: int | None = None) -> dict[str, str]:
    _valid_scope(artifact_id, tenant_id)
    expiry = _valid_expiry(expires if expires is not None else int(time.time()) + DEFAULT_TOKEN_TTL_S, check_current=False)
    encoded = _encode_claims({"artifact_id": artifact_id, "tenant_id": tenant_id, "exp": expiry})
    return {"tenant_id": tenant_id, "expires": str(expiry), "signature": _signature(encoded)}


def verify_signed_query(artifact_id: str, tenant_id: str, expires: int, signature: str) -> None:
    _valid_scope(artifact_id, tenant_id)
    _valid_expiry(expires)
    if not isinstance(signature, str) or not re.fullmatch(r"[a-f0-9]{64}", signature):
        raise ArtifactAccessError("invalid artifact signature")
    encoded = _encode_claims({"artifact_id": artifact_id, "tenant_id": tenant_id, "exp": expires})
    if not hmac.compare_digest(signature, _signature(encoded)):
        log.warning("artifact query signature rejected for artifact %s", artifact_id)
        raise ArtifactAccessError("invalid artifact signature")


def download_verified(url: str, expected_sha256: str, fetch: Callable[[str], bytes], attempts: int = 2) -> bytes:
    if not re.fullmatch(r"[a-f0-9]{64}", expected_sha256):
        raise ValueError("expected_sha256 must be a lowercase SHA-256 hex digest")
    if isinstance(attempts, bool) or not isinstance(attempts, int) or attempts < 1:
        raise ValueError("attempts must be a positive integer")
    for attempt in range(1, attempts + 1):
        data = fetch(url)
        if not isinstance(data, bytes):
            raise TypeError("artifact fetch must return bytes")
        actual = hashlib.sha256(data).hexdigest()
        if hmac.compare_digest(actual, expected_sha256):
            return data
        log.warning("artifact digest mismatch attempt=%d expected=%s actual=%s", attempt, expected_sha256, actual)
    raise ArtifactIntegrityError(f"SHA-256 mismatch after {attempts} attempts")
