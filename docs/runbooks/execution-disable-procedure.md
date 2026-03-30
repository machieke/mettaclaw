# Execution Disable Procedure

Emergency steps:
1. Ensure caller has admin role.
2. Execute `set_execution_enabled(admin_session_id, False)`.
3. Confirm flag `execution.global_enabled` is false.
4. Validate new intents fail with `execution_disabled`.
5. Keep signal feed and read-only endpoints operational.
6. Re-enable only after risk/adapter incident closure.
