# Production Deployment

Use this checklist together with:
- `docs/runbooks/staged-rollout-plan.md`
- `docs/runbooks/secrets-handling-audit.md`

1. Apply migrations during maintenance window.
2. Deploy application version with execution kill switch default enabled status reviewed.
3. Register approved adapters and venue flags.
4. Verify admin user provisioning.
5. Run post-deploy checks:
   - challenge signing and session issuance
   - subscription event ingestion
   - signal generation freshness
   - risk evaluation and intent creation
6. Confirm audit events are flowing with trace IDs.
