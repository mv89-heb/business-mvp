# Cost Approval Artifact — Security Contract (Design)

**Status:** design contract only; not implemented by this document.  
**Scope:** private developer provisioning workflow. This artifact is not customer-facing and does not grant a customer access to the developer wizard.

## Why this gate is required

The current Neon gate accepts the literal Python boolean `True` for `neon_free_tier_verified`. The repository's recovery documentation explicitly describes this as a manual developer attestation, not provider evidence. A boolean is not bound to a specific plan, business, account, region, resource set, or time window; it can therefore be accidentally reused after the plan changes.

Until the artifact, verifier, atomic consumption store, and tests are implemented, the existing live provisioning path must remain separately gated by its existing explicit confirmation and fresh provider preflight. This design must not be represented in UI or logs as implemented or provider-verified.

## Artifact payload

Use a versioned, canonical JSON payload with at least:

- `schema_version` — fixed supported version.
- `approval_id` — cryptographically random identifier.
- `business_slug` — normalized stable business identity.
- `plan_fingerprint` — SHA-256 of canonicalized, allowlisted provisioning inputs.
- `provider_scope` — exact GitHub owner, Neon organization, and Render workspace identifiers.
- `resource_intent` — repository visibility, Neon region/compute/storage tier, Render service plan/region, and requested modules.
- `cost_policy` — maximum permitted recurring and one-time cost, both exactly zero for the zero-cost policy; currency and billing period must be explicit.
- `evidence` — timestamped provider/account/plan/quota evidence references and their freshness; never store credentials or raw secret-bearing responses.
- `issued_at`, `expires_at` — short bounded validity interval.
- `nonce` — unique one-use value.
- `issuer` — authenticated developer identity and approval method.

Canonicalization must be deterministic (UTF-8, stable key ordering, no duplicate keys, normalized identifiers and explicit units). Unknown fields and unsupported schema versions must fail closed.

## Signature and key handling

- Sign the canonical payload using an asymmetric signature scheme (Ed25519 is the preferred initial choice).
- Keep the signing private key in a provider secret store or dedicated KMS; never in Git, the plan file, browser storage, audit records, or application logs.
- Keep only the verification public key in the application configuration.
- Key rotation must support a bounded key identifier and an explicit verification-key allowlist.
- Never accept an unsigned artifact, an unknown key ID, a malformed signature, or a signature over non-canonical bytes.
- Do not introduce a fallback to a shared hard-coded key or a developer-supplied `True` flag.

## Verification immediately before writes

Immediately before the first provider write, and again before each subsequent provider write if the approved scope can change:

1. Verify signature, schema version, issuer authorization, issue/expiry times, and nonce.
2. Recompute the plan fingerprint from the exact execution plan; compare in constant time.
3. Match the business slug and all three provider scopes exactly.
4. Re-run read-only provider preflight and compare resource names, ownership, visibility, region, source, branch, plan/tier, quotas, and all cost-relevant settings with the artifact.
5. Require current, attributable evidence that the selected configuration remains zero-cost. A developer signature alone is not evidence of provider eligibility or pricing.
6. Atomically consume the nonce/approval ID for this workflow before any write. A duplicate or concurrent consume must fail.
7. Stop if any price, quota, eligibility, provider response, account scope, or relevant configuration is unknown or has changed.

An approval is invalidated by any change to the plan, modules, business slug, provider account/workspace, resource configuration, cost policy, evidence freshness, or expiry. Never silently re-sign or broaden an approval during execution.

## Idempotency, recovery, and audit

- Persist only approval ID, payload hash, key ID, issuer ID, timestamps, consumption state, workflow ID, and sanitized reason codes.
- Do not persist the signature payload if it contains sensitive business information; do not persist provider credentials, database URLs, raw account responses, or secrets.
- Use a unique database constraint / transactional compare-and-set for one-time consumption. A process-local lock is insufficient for multi-worker deployment.
- A consumed approval is not reusable after a timeout. Recovery must reconcile the existing create-intent using the provider-specific recovery markers; it must not send a second POST merely because the approval is unavailable.
- Audit records must contain decision codes and hashes, not raw payloads or secrets.

## Required tests before implementation can be enabled

1. Valid signature and exact matching plan/scope is accepted.
2. Modified payload, signature, unknown key ID, unknown field, or unsupported version is rejected.
3. Expired, not-yet-valid, revoked, or unauthorized-issuer approval is rejected.
4. Changed plan fingerprint, slug, provider account, region, tier, module, or resource intent is rejected.
5. Missing, stale, contradictory, or non-zero provider cost evidence is rejected.
6. Two concurrent consumers cannot consume the same approval.
7. Replayed approval and approval from another business/workflow are rejected.
8. Every rejection occurs before the first provider write.
9. Exceptions and audit output never contain private keys, signatures where unnecessary, API tokens, connection strings, or raw provider responses.
10. Recovery after a consumed approval uses existing intent markers and performs GET-only reconciliation; no blind create retry.

## Rollout boundary

Implement in separate changes: (1) typed payload and canonicalization, (2) signature verification and key rotation, (3) persistent atomic one-use consumption, (4) provider evidence adapters, (5) UI approval flow and audit, (6) end-to-end mocked tests. Keep live execution disabled until every required test passes and the provider evidence sources are demonstrably authoritative and current.

This contract does not claim that GitHub, Neon, or Render provide a universal zero-cost attestation API. Where a provider cannot supply reliable cost/eligibility evidence, the correct result is **blocked / unknown**, not an inferred free tier.
