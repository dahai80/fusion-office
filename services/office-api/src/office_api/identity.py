import base64
import hashlib
import hmac
import json
import logging
import os
import time
from collections.abc import Mapping
from dataclasses import dataclass

log = logging.getLogger("office_api.identity")


class DeckAccessError(PermissionError):
    def __init__(self, message: str, code: str = "E_DECK_FORBIDDEN") -> None:
        super().__init__(message)
        self.code = code


class IdentityConfigurationError(RuntimeError):
    pass


@dataclass(frozen=True)
class CallerContext:
    tenant_id: str
    owner_id: str
    role: str = "editor"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def _identity_key() -> bytes:
    key = os.environ.get("FUSION_OFFICE_IDENTITY_HMAC_KEY", "").strip()
    if len(key.encode("utf-8")) < 32:
        raise IdentityConfigurationError("FUSION_OFFICE_IDENTITY_HMAC_KEY must contain at least 32 bytes")
    return key.encode("utf-8")


def authenticate(headers: Mapping[str, str]) -> CallerContext:
    caller_header = headers.get("X-Fusion-Caller") or headers.get("x-fusion-caller") or ""
    if not caller_header:
        raise DeckAccessError("caller identity required", "E_CALLER_IDENTITY_REQUIRED")
    try:
        encoded, supplied = caller_header.split(".", 1)
        expected = hmac.new(_identity_key(), encoded.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(supplied, expected):
            raise ValueError("signature mismatch")
        claims = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        tenant_id = claims["tenant_id"]
        owner_id = claims["owner_id"]
        role = claims.get("role", "editor")
        expires = claims["exp"]
        if not all(isinstance(value, str) and 0 < len(value) <= 256 for value in (tenant_id, owner_id, role)):
            raise ValueError("invalid identity fields")
        if not isinstance(expires, int) or expires <= int(time.time()):
            raise ValueError("identity expired")
        return CallerContext(tenant_id=tenant_id, owner_id=owner_id, role=role)
    except DeckAccessError:
        raise
    except IdentityConfigurationError:
        raise
    except (ValueError, KeyError, TypeError, UnicodeError, json.JSONDecodeError) as error:
        log.warning("caller identity rejected: %s", type(error).__name__)
        raise DeckAccessError("invalid caller identity", "E_CALLER_IDENTITY_INVALID") from error


def caller_headers(secret: str, tenant: str, owner: str, role: str = "editor", expires: int | None = None) -> dict[str, str]:
    claims = {"tenant_id": tenant, "owner_id": owner, "role": role, "exp": expires or int(time.time()) + 300}
    encoded = base64.urlsafe_b64encode(json.dumps(claims, separators=(",", ":")).encode()).decode().rstrip("=")
    signature = hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()
    return {"X-Fusion-Caller": f"{encoded}.{signature}"}
