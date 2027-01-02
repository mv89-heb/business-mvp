"""Ed25519-signed, plan-bound cost approval artifacts.

This module verifies approval authenticity and scope only. It does not prove
provider pricing/free-tier eligibility and does not implement one-time storage.
Private keys must be supplied by a secret manager at the call boundary.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import time
from collections.abc import Mapping
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

_APPROVAL_SCHEMA_VERSION = 1
_AUDIENCE = "developer-provisioning-center"
_PROVIDERS = ("github", "neon", "render")
_REQUIRED_FIELDS = {
    "schema_version", "audience", "approval_id", "key_id",
    "business_slug", "plan_fingerprint", "provider_accounts",
    "issued_at", "expires_at",
}
_HEX_256 = re.compile(r"^[0-9a-f]{64}$")
_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_KEY_ID = re.compile(r"^[A-Za-z0-9._-]{1,80}$")


class CostApprovalError(ValueError):
    """Raised when a signed cost approval is invalid or out of scope."""


def _canonical_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")


def _b64url_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _b64url_decode(value: Any) -> bytes:
    if not isinstance(value, str) or not value or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise CostApprovalError("signature encoding is invalid")
    try:
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except (ValueError, base64.binascii.Error) as exc:
        raise CostApprovalError("signature encoding is invalid") from exc


def _validate_scope(
    *, business_slug: Any, plan_fingerprint: Any, provider_accounts: Any
) -> dict[str, str]:
    if not isinstance(business_slug, str) or not _SLUG.fullmatch(business_slug):
        raise CostApprovalError("business slug is invalid")
    if not isinstance(plan_fingerprint, str) or not _HEX_256.fullmatch(plan_fingerprint):
        raise CostApprovalError("plan fingerprint is invalid")
    if not isinstance(provider_accounts, Mapping) or set(provider_accounts) != set(_PROVIDERS):
        raise CostApprovalError("provider account scope must identify GitHub, Neon and Render")
    if any(not isinstance(provider_accounts[name], str) or not provider_accounts[name].strip()
           for name in _PROVIDERS):
        raise CostApprovalError("provider account identifiers must be non-empty text")
    return {name: provider_accounts[name].strip() for name in _PROVIDERS}


def _load_private_key(value: bytes | Ed25519PrivateKey) -> Ed25519PrivateKey:
    if isinstance(value, Ed25519PrivateKey):
        return value
    if not isinstance(value, bytes):
        raise CostApprovalError("private key must be PEM bytes or an Ed25519 key")
    try:
        key = serialization.load_pem_private_key(value, password=None)
    except (TypeError, ValueError) as exc:
        raise CostApprovalError("private key could not be loaded") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise CostApprovalError("private key must use Ed25519")
    return key


def _load_public_key(value: bytes | Ed25519PublicKey) -> Ed25519PublicKey:
    if isinstance(value, Ed25519PublicKey):
        return value
    if not isinstance(value, bytes):
        raise CostApprovalError("public key must be PEM bytes or an Ed25519 key")
    try:
        key = serialization.load_pem_public_key(value)
    except (TypeError, ValueError) as exc:
        raise CostApprovalError("public key could not be loaded") from exc
    if not isinstance(key, Ed25519PublicKey):
        raise CostApprovalError("public key must use Ed25519")
    return key


def sign_cost_approval(
    *,
    approval_id: str,
    key_id: str,
    business_slug: str,
    plan_fingerprint: str,
    provider_accounts: Mapping[str, str],
    issued_at: int,
    expires_at: int,
    private_key: bytes | Ed25519PrivateKey,
) -> dict[str, Any]:
    """Create a signed artifact. Timestamps are UTC Unix seconds."""
    if not isinstance(approval_id, str) or not approval_id.strip() or len(approval_id) > 120:
        raise CostApprovalError("approval id is invalid")
    if not isinstance(key_id, str) or not _KEY_ID.fullmatch(key_id):
        raise CostApprovalError("key id is invalid")
    if type(issued_at) is not int or type(expires_at) is not int:
        raise CostApprovalError("approval timestamps must be integers")
    if issued_at < 0 or expires_at <= issued_at:
        raise CostApprovalError("approval time window is invalid")
    scope = _validate_scope(
        business_slug=business_slug,
        plan_fingerprint=plan_fingerprint,
        provider_accounts=provider_accounts,
    )
    payload = {
        "schema_version": _APPROVAL_SCHEMA_VERSION,
        "audience": _AUDIENCE,
        "approval_id": approval_id.strip(),
        "key_id": key_id,
        "business_slug": business_slug,
        "plan_fingerprint": plan_fingerprint,
        "provider_accounts": scope,
        "issued_at": issued_at,
        "expires_at": expires_at,
    }
    signature = _load_private_key(private_key).sign(_canonical_bytes(payload))
    return {"payload": payload, "signature": _b64url_encode(signature)}


def verify_cost_approval(
    artifact: Mapping[str, Any],
    *,
    public_keys: Mapping[str, bytes | Ed25519PublicKey],
    expected_business_slug: str,
    expected_plan_fingerprint: str,
    expected_provider_accounts: Mapping[str, str],
    now: int | None = None,
    max_lifetime_seconds: int = 86400,
) -> dict[str, Any]:
    """Verify signature, time window and exact plan/business/provider binding."""
    if not isinstance(artifact, Mapping) or set(artifact) != {"payload", "signature"}:
        raise CostApprovalError("approval artifact structure is invalid")
    payload = artifact["payload"]
    if not isinstance(payload, Mapping) or set(payload) != _REQUIRED_FIELDS:
        raise CostApprovalError("approval payload structure is invalid")
    if payload.get("schema_version") != _APPROVAL_SCHEMA_VERSION or payload.get("audience") != _AUDIENCE:
        raise CostApprovalError("approval schema or audience is unsupported")
    key_id = payload.get("key_id")
    if not isinstance(key_id, str) or key_id not in public_keys:
        raise CostApprovalError("approval signing key is not trusted")
    _validate_scope(
        business_slug=payload.get("business_slug"),
        plan_fingerprint=payload.get("plan_fingerprint"),
        provider_accounts=payload.get("provider_accounts"),
    )
    if payload["business_slug"] != expected_business_slug:
        raise CostApprovalError("approval business does not match")
    expected_scope = _validate_scope(
        business_slug=expected_business_slug,
        plan_fingerprint=expected_plan_fingerprint,
        provider_accounts=expected_provider_accounts,
    )
    if payload["plan_fingerprint"] != expected_plan_fingerprint:
        raise CostApprovalError("approval plan fingerprint does not match")
    if dict(payload["provider_accounts"]) != expected_scope:
        raise CostApprovalError("approval provider accounts do not match")
    issued_at, expires_at = payload.get("issued_at"), payload.get("expires_at")
    if type(issued_at) is not int or type(expires_at) is not int:
        raise CostApprovalError("approval timestamps must be integers")
    if type(max_lifetime_seconds) is not int or max_lifetime_seconds <= 0:
        raise CostApprovalError("maximum approval lifetime is invalid")
    if issued_at < 0 or expires_at <= issued_at or expires_at - issued_at > max_lifetime_seconds:
        raise CostApprovalError("approval lifetime is invalid")
    current = int(time.time()) if now is None else now
    if type(current) is not int or current < 0 or current < issued_at or current >= expires_at:
        raise CostApprovalError("approval is not currently valid")
    try:
        _load_public_key(public_keys[key_id]).verify(
            _b64url_decode(artifact["signature"]), _canonical_bytes(payload)
        )
    except CostApprovalError:
        raise
    except Exception as exc:
        raise CostApprovalError("approval signature verification failed") from exc
    return dict(payload)
