# Secrets Handling Audit

## Scope
Audit runtime secret handling before each production release.

## Required Checks
1. No secrets are committed in Git history for release branch.
2. `.env` files are excluded from source control and deployment artifacts.
3. Production secrets are injected via environment or secret manager, not hardcoded.
4. Admin shared secret (`OMEGACLAW_ADMIN_SHARED_SECRET`) is set when admin APIs are internet-exposed.
5. RPC/API keys are scoped to least privilege and rotated on schedule.

## Application-Specific Secret Inputs
1. `OMEGACLAW_ADMIN_SHARED_SECRET`
2. EVM execution credentials (`EVM_PRIVATE_KEY`, adapter API keys, RPC auth tokens)
3. External provider keys (if enabled)

## Logging and Telemetry Guardrails
1. Verify startup logs do not print raw secret values.
2. Verify request/response logs do not include bearer tokens/private keys.
3. Verify trace payloads store only non-sensitive metadata.

## Rotation Procedure (Minimal)
1. Generate new secret in secret manager.
2. Deploy secret to staging and run smoke tests.
3. Roll to production during low-risk window.
4. Validate admin/auth and adapter connectivity.
5. Revoke old secret after verification.

## Release Gate
Do not proceed to full rollout if any check above fails.
