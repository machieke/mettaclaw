# Staging Deployment

1. Provision isolated SQLite/Postgres-compatible backing store.
2. Set environment variables for session/entitlement/intent TTLs.
3. Run migration startup through `Database.run_migrations()`.
4. Boot service and execute `bootstrap()` once.
5. Seed test wallets and subscription events.
6. Validate smoke flow:
   - wallet connect
   - entitlement sync
   - signal generation
   - assisted execution
7. Enable dashboards on audit + risk + execution attempts.
