import copy

import pytest

from business_app.provisioning import build_provisioning_plan
from business_app.provisioning.canonical_plan import (
    CanonicalPlanError,
    canonical_plan_json,
    plan_fingerprint,
)


def make_plan(**overrides):
    values = {
        "business_name": "עסק בדיקה",
        "slug": "test-business",
        "category": "services",
        "modules": ["lead_capture", "lead_management"],
    }
    values.update(overrides)
    return build_provisioning_plan(**values)


def test_fingerprint_is_stable_and_excludes_volatile_execution_metadata():
    first = make_plan()
    second = copy.deepcopy(first)
    second["created_at"] = "2030-01-01T00:00:00+00:00"
    second["execution_status"] = "completed"
    second["warnings"] = ["different runtime warning"]
    assert plan_fingerprint(first) == plan_fingerprint(second)


def test_fingerprint_changes_when_business_identity_or_modules_change():
    base = make_plan()
    changed_business = make_plan(business_name="עסק אחר")
    changed_modules = make_plan(
        modules=["lead_capture", "lead_management", "whatsapp_inbound"]
    )
    assert plan_fingerprint(base) != plan_fingerprint(changed_business)
    assert plan_fingerprint(base) != plan_fingerprint(changed_modules)


def test_fingerprint_changes_when_provider_resource_intent_changes():
    plan = make_plan()
    changed = copy.deepcopy(plan)
    render = next(item for item in changed["infrastructure"]["resources"] if item["provider"] == "render")
    render["plan"] = "starter"
    assert plan_fingerprint(plan) != plan_fingerprint(changed)


def test_resource_order_does_not_change_fingerprint():
    plan = make_plan()
    reordered = copy.deepcopy(plan)
    reordered["infrastructure"]["resources"].reverse()
    assert plan_fingerprint(plan) == plan_fingerprint(reordered)


def test_unknown_identity_field_fails_closed():
    plan = make_plan()
    plan["business"]["unexpected_secret_field"] = "must-not-be-ignored"
    with pytest.raises(CanonicalPlanError, match="unsupported fields"):
        plan_fingerprint(plan)


def test_missing_provider_resource_fails_closed():
    plan = make_plan()
    plan["infrastructure"]["resources"].pop()
    with pytest.raises(CanonicalPlanError, match="Plan must define GitHub, Neon and Render resources"):
        plan_fingerprint(plan)


def test_canonical_json_is_compact_sorted_and_does_not_include_runtime_fields():
    plan = make_plan()
    serialized = canonical_plan_json(plan)
    assert '"fingerprint_schema_version":1' in serialized
    assert "created_at" not in serialized
    assert "execution_status" not in serialized


def test_fingerprint_is_sha256_hex():
    fingerprint = plan_fingerprint(make_plan())
    assert len(fingerprint) == 64
    int(fingerprint, 16)


def test_boolean_plan_version_is_not_accepted_as_integer_version():
    plan = make_plan()
    plan["plan_version"] = True
    with pytest.raises(CanonicalPlanError, match="Unsupported provisioning plan version"):
        plan_fingerprint(plan)


def test_non_string_provider_identifier_fails_closed():
    plan = make_plan()
    plan["infrastructure"]["resources"][0]["provider"] = []
    with pytest.raises(CanonicalPlanError, match="supported provider"):
        plan_fingerprint(plan)


def test_non_boolean_cost_flags_fail_closed():
    plan = make_plan()
    plan["cost_policy"]["paid_resources_allowed"] = 0
    with pytest.raises(CanonicalPlanError, match="must be booleans"):
        plan_fingerprint(plan)


def test_resource_runtime_status_does_not_change_fingerprint():
    plan = make_plan()
    changed = copy.deepcopy(plan)
    changed["infrastructure"]["resources"][0]["status"] = "created"
    assert plan_fingerprint(plan) == plan_fingerprint(changed)
