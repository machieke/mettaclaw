# Rollback Procedure

1. Enable execution kill switch before rollback.
2. Deploy prior stable service version.
3. Re-run migration compatibility checks (no destructive down migration assumed).
4. Validate:
   - sessions
   - entitlement checks
   - signal feed
   - intent history visibility
5. Re-open execution only after adapter and risk smoke tests pass.
