import copy

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from business_app.provisioning.approval_artifact import (
    CostApprovalError,
    sign_cost_approval,
    verify_cost_approval,
)


@pytest.fixture
def approval_material():
    private = Ed25519PrivateKey.generate()
    private_pem = private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_pem = private.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    scope = {"github": "owner/repo", "neon": "project-123", "render": "service-456"}
    artifact = sign_cost_approval(
        approval_id="approval-test-1",
        key_id="test-key-1",
        business_slug="sample-business",
        plan_fingerprint="a" * 64,
        provider_accounts=scope,
        issued_at=1000,
        expires_at=1600,
        private_key=private_pem,
    )
    return artifact, {"test-key-1": public_pem}, scope


def verify(artifact, keys, scope, **kwargs):
    return verify_cost_approval(
        artifact,
        public_keys=keys,
        expected_business_slug="sample-business",
        expected_plan_fingerprint="a" * 64,
        expected_provider_accounts=scope,
        now=1200,
        **kwargs,
    )


def test_valid_ed25519_approval_verifies(approval_material):
    artifact, keys, scope = approval_material
    payload = verify(artifact, keys, scope)
    assert payload["approval_id"] == "approval-test-1"
    assert payload["audience"] == "developer-provisioning-center"


def test_tampered_payload_is_rejected(approval_material):
    artifact, keys, scope = approval_material
    changed = copy.deepcopy(artifact)
    changed["payload"]["business_slug"] = "other-business"
    with pytest.raises(CostApprovalError, match="business does not match"):
        verify(changed, keys, scope)


def test_tampered_signature_is_rejected(approval_material):
    artifact, keys, scope = approval_material
    changed = copy.deepcopy(artifact)
    changed["signature"] = "invalid-signature"
    with pytest.raises(CostApprovalError, match="signature encoding"):
        verify(changed, keys, scope)


def test_unknown_key_id_is_rejected(approval_material):
    artifact, keys, scope = approval_material
    changed = copy.deepcopy(artifact)
    changed["payload"]["key_id"] = "untrusted"
    with pytest.raises(CostApprovalError, match="not trusted"):
        verify(changed, keys, scope)


def test_expired_approval_is_rejected(approval_material):
    artifact, keys, scope = approval_material
    with pytest.raises(CostApprovalError, match="not currently valid"):
        verify_cost_approval(
            artifact, public_keys=keys, expected_business_slug="sample-business",
            expected_plan_fingerprint="a" * 64, expected_provider_accounts=scope, now=1600,
        )


def test_changed_plan_fingerprint_is_rejected(approval_material):
    artifact, keys, scope = approval_material
    with pytest.raises(CostApprovalError, match="fingerprint does not match"):
        verify_cost_approval(
            artifact, public_keys=keys, expected_business_slug="sample-business",
            expected_plan_fingerprint="b" * 64, expected_provider_accounts=scope, now=1200,
        )


def test_changed_provider_account_is_rejected(approval_material):
    artifact, keys, scope = approval_material
    changed_scope = dict(scope, render="another-service")
    with pytest.raises(CostApprovalError, match="provider accounts do not match"):
        verify(artifact, keys, changed_scope)


def test_boolean_timestamp_is_rejected(approval_material):
    artifact, keys, scope = approval_material
    changed = copy.deepcopy(artifact)
    changed["payload"]["issued_at"] = True
    with pytest.raises(CostApprovalError, match="timestamps must be integers"):
        verify(changed, keys, scope)


def test_approval_lifetime_over_limit_is_rejected(approval_material):
    artifact, keys, scope = approval_material
    changed = copy.deepcopy(artifact)
    changed["payload"]["expires_at"] = 1000 + 86401
    # Re-signing is required to reach lifetime validation without signature failure.
    private = Ed25519PrivateKey.generate()
    changed = sign_cost_approval(
        approval_id="long", key_id="test-key-1", business_slug="sample-business",
        plan_fingerprint="a" * 64, provider_accounts=scope, issued_at=1000,
        expires_at=1000 + 86401, private_key=private,
    )
    keys = {"test-key-1": private.public_key()}
    with pytest.raises(CostApprovalError, match="lifetime is invalid"):
        verify(changed, keys, scope)


def test_extra_artifact_field_is_rejected(approval_material):
    artifact, keys, scope = approval_material
    changed = dict(artifact, extra="ignored?")
    with pytest.raises(CostApprovalError, match="structure is invalid"):
        verify(changed, keys, scope)
