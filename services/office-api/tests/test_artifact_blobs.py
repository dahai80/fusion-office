import hashlib
import time

import pytest

from office_api.artifact_blobs import (
    ArtifactAccessError,
    ArtifactIntegrityError,
    create_artifact_token,
    download_verified,
    signed_artifact_query,
    verify_artifact_token,
    verify_signed_query,
)
from office_api.identity import IdentityConfigurationError

TEST_SECRET = "test-secret-32-byte-minimum-value"
ARTIFACT_ID = "a" * 32


@pytest.fixture(autouse=True)
def identity_key(monkeypatch):
    monkeypatch.setenv("FUSION_OFFICE_IDENTITY_HMAC_KEY", TEST_SECRET)


def test_artifact_token_round_trip():
    token = create_artifact_token(ARTIFACT_ID, "tenant-a", expires=int(time.time()) + 60)
    assert verify_artifact_token(token, ARTIFACT_ID, "tenant-a") is None


@pytest.mark.parametrize("artifact_id,tenant_id", [("b" * 32, "tenant-a"), (ARTIFACT_ID, "tenant-b")])
def test_artifact_token_rejects_wrong_scope(artifact_id, tenant_id):
    token = create_artifact_token(ARTIFACT_ID, "tenant-a")
    with pytest.raises(ArtifactAccessError):
        verify_artifact_token(token, artifact_id, tenant_id)


def test_artifact_token_rejects_bad_signature_and_expiry():
    token = create_artifact_token(ARTIFACT_ID, "tenant-a")
    with pytest.raises(ArtifactAccessError):
        verify_artifact_token(token[:-1] + ("0" if token[-1] != "0" else "1"), ARTIFACT_ID, "tenant-a")
    expired = create_artifact_token(ARTIFACT_ID, "tenant-a", expires=1)
    with pytest.raises(ArtifactAccessError):
        verify_artifact_token(expired, ARTIFACT_ID, "tenant-a")


@pytest.mark.parametrize("token", ["", "not-a-token", "....", "a.b.c"])
def test_artifact_token_rejects_malformed(token):
    with pytest.raises(ArtifactAccessError):
        verify_artifact_token(token, ARTIFACT_ID, "tenant-a")


def test_short_identity_key_fails_closed(monkeypatch):
    monkeypatch.setenv("FUSION_OFFICE_IDENTITY_HMAC_KEY", "short")
    with pytest.raises(IdentityConfigurationError):
        create_artifact_token(ARTIFACT_ID, "tenant-a")


def test_signed_query_round_trip_and_scope():
    query = signed_artifact_query(ARTIFACT_ID, "tenant-a")
    verify_signed_query(ARTIFACT_ID, "tenant-a", int(query["expires"]), query["signature"])
    with pytest.raises(ArtifactAccessError):
        verify_signed_query(ARTIFACT_ID, "tenant-b", int(query["expires"]), query["signature"])
    with pytest.raises(ArtifactAccessError):
        verify_signed_query(ARTIFACT_ID, "tenant-a", 1, query["signature"])


def test_download_verified_returns_matching_bytes():
    expected = b"artifact bytes"
    digest = hashlib.sha256(expected).hexdigest()
    assert download_verified("/v1/artifacts/id", digest, lambda url: expected) == expected


def test_download_verified_retries_one_digest_mismatch():
    expected = b"correct"
    digest = hashlib.sha256(expected).hexdigest()
    responses = iter([b"corrupt", expected])
    calls = []

    def fetch(url):
        calls.append(url)
        return next(responses)

    assert download_verified("/v1/artifacts/id", digest, fetch) == expected
    assert calls == ["/v1/artifacts/id", "/v1/artifacts/id"]


def test_download_verified_fails_loud_after_repeated_mismatch():
    digest = hashlib.sha256(b"correct").hexdigest()
    calls = []

    def fetch(url):
        calls.append(url)
        return b"corrupt"

    with pytest.raises(ArtifactIntegrityError, match="SHA-256 mismatch"):
        download_verified("/v1/artifacts/id", digest, fetch)
    assert len(calls) == 2
