# Signed Cost Approval Artifact – implementation boundary

This module implements an Ed25519 signature envelope bound to one canonical
provisioning plan, one business slug, and exact GitHub/Neon/Render account
identifiers.

## API

- `sign_cost_approval(...)` accepts a private Ed25519 PEM key (or key object)
  from the caller. The module never reads environment variables or writes keys.
- `verify_cost_approval(...)` requires an explicit trusted-key map and the
  expected business, plan fingerprint, and provider account identifiers.
- Timestamps are UTC Unix seconds. The default maximum validity window is 24h.

## Security boundary

A valid signature proves that a trusted signing key approved the exact payload.
It does **not** prove that any provider plan is free, that quota is available,
or that the account belongs to the intended customer. Provider evidence must be
checked independently immediately before any write operation.

This module does not persist or consume approvals. It therefore does not yet
prevent replay by itself. A later PostgreSQL transaction must atomically claim
`approval_id` with a unique constraint and bind the consumed record to the
same fingerprint and business. Do not connect this module directly to provider
write operations until that one-time store and provider evidence gate exist.

No live keys, provider credentials, secrets, or resource creation are included.
