"""Canonical, secret-free provisioning plan fingerprints.

This module is deliberately pure: it never contacts providers, reads secrets,
or performs provisioning writes.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping

FINGERPRINT_SCHEMA_VERSION = 1

_BUSINESS_KEYS = {"name", "slug", "category", "category_label", "tagline", "contact", "branding", "services"}
_CONTACT_KEYS = {"phone_display", "phone_href", "whatsapp_number_display", "whatsapp_url", "address", "service_area"}
_BRANDING_KEYS = {"primary_color", "accent_color", "font_family"}
_COST_KEYS = {"requested_render_plan", "paid_resources_allowed", "live_price_check_required", "note"}
_COST_REQUIRED_KEYS = {"requested_render_plan", "paid_resources_allowed", "live_price_check_required"}
_RESOURCE_KEYS = {"provider", "kind", "name", "visibility", "region", "plan", "status", "idempotency_key"}
_EXPECTED_PROVIDERS = {"github", "neon", "render"}


class CanonicalPlanError(ValueError):
    """Raised when a plan cannot be fingerprinted without ambiguity."""


def _require_mapping(value: Any, label: str, allowed: set[str]) -> dict:
    if not isinstance(value, Mapping):
        raise CanonicalPlanError(f"{label} must be an object")
    unknown = set(value) - allowed
    if unknown:
        raise CanonicalPlanError(f"{label} contains unsupported fields")
    if any(not isinstance(key, str) for key in value):
        raise CanonicalPlanError(f"{label} contains a non-text key")
    return dict(value)


def _json_value(value: Any, label: str) -> Any:
    """Validate JSON-safe values while preserving list order and scalar types."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise CanonicalPlanError(f"{label} contains a non-finite number")
        return value
    if isinstance(value, list):
        return [_json_value(item, label) for item in value]
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise CanonicalPlanError(f"{label} contains a non-text key")
        return {key: _json_value(value[key], label) for key in sorted(value)}
    raise CanonicalPlanError(f"{label} contains a non-JSON value")


def canonical_plan_payload(plan: Mapping[str, Any]) -> dict:
    """Return the versioned allowlisted payload used for SHA-256 fingerprinting.

    Volatile execution metadata (timestamps, status, warnings and readiness)
    is intentionally excluded. Unknown fields in identity-bearing objects fail
    closed so a new provisioning input cannot silently escape the fingerprint.
    """
    if not isinstance(plan, Mapping):
        raise CanonicalPlanError("Plan must be an object")
    if type(plan.get("plan_version")) is not int or plan.get("plan_version") != 1:
        raise CanonicalPlanError("Unsupported provisioning plan version")

    business = _require_mapping(plan.get("business"), "business", _BUSINESS_KEYS)
    for required in ("name", "slug", "category", "contact", "branding", "services"):
        if required not in business:
            raise CanonicalPlanError(f"business is missing {required}")
    contact = _require_mapping(business["contact"], "business.contact", _CONTACT_KEYS)
    branding = _require_mapping(business["branding"], "business.branding", _BRANDING_KEYS)
    if not isinstance(business["services"], list):
        raise CanonicalPlanError("business.services must be a list")

    application = _require_mapping(plan.get("application"), "application", {"modules", "module_details"})
    modules = application.get("modules")
    if not isinstance(modules, list) or any(not isinstance(item, str) for item in modules):
        raise CanonicalPlanError("application.modules must be a list of strings")
    if modules != sorted(set(modules)):
        raise CanonicalPlanError("application.modules must be unique and sorted")

    infrastructure = _require_mapping(
        plan.get("infrastructure"), "infrastructure", {"region", "region_label", "resources"}
    )
    resources = infrastructure.get("resources")
    if not isinstance(resources, list):
        raise CanonicalPlanError("infrastructure.resources must be a list")
    normalized_resources = []
    seen_providers = set()
    for resource in resources:
        item = _require_mapping(resource, "resource", _RESOURCE_KEYS)
        provider = item.get("provider")
        if not isinstance(provider, str) or provider not in _EXPECTED_PROVIDERS or provider in seen_providers:
            raise CanonicalPlanError("Resources must contain each supported provider exactly once")
        seen_providers.add(provider)
        for required in ("kind", "name", "idempotency_key"):
            if not isinstance(item.get(required), str) or not item[required]:
                raise CanonicalPlanError(f"resource.{required} is required")
        normalized_resources.append({key: value for key, value in item.items() if key != "status"})
    if seen_providers != _EXPECTED_PROVIDERS:
        raise CanonicalPlanError("Plan must define GitHub, Neon and Render resources")
    normalized_resources.sort(key=lambda item: item["provider"])

    cost = _require_mapping(plan.get("cost_policy"), "cost_policy", _COST_KEYS)
    if not _COST_REQUIRED_KEYS.issubset(cost):
        raise CanonicalPlanError("cost_policy is missing required fields")
    if not isinstance(cost["requested_render_plan"], str):
        raise CanonicalPlanError("cost_policy.requested_render_plan must be text")
    if type(cost["paid_resources_allowed"]) is not bool or type(cost["live_price_check_required"]) is not bool:
        raise CanonicalPlanError("cost_policy flags must be booleans")
    # The explanatory note is deliberately excluded; policy values are included.
    cost_policy = {key: cost[key] for key in sorted(_COST_REQUIRED_KEYS)}

    payload = {
        "fingerprint_schema_version": FINGERPRINT_SCHEMA_VERSION,
        "plan_version": plan["plan_version"],
        "plan_id": plan.get("plan_id"),
        "ownership_mode": plan.get("ownership_mode"),
        "business": {
            "name": business["name"],
            "slug": business["slug"],
            "category": business["category"],
            "category_label": business.get("category_label", ""),
            "tagline": business.get("tagline", ""),
            "contact": contact,
            "branding": branding,
            "services": business["services"],
        },
        "modules": modules,
        "region": infrastructure.get("region"),
        "resources": normalized_resources,
        "cost_policy": cost_policy,
    }
    return _json_value(payload, "plan")


def canonical_plan_json(plan: Mapping[str, Any]) -> str:
    """Serialize a plan payload as deterministic JSON text."""
    return json.dumps(
        canonical_plan_payload(plan),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def plan_fingerprint(plan: Mapping[str, Any]) -> str:
    """Return the lowercase SHA-256 hex digest of the canonical plan payload."""
    return hashlib.sha256(canonical_plan_json(plan).encode("utf-8")).hexdigest()
