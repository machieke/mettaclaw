# OmegaClaw AaaS — Codex Implementation Plan

## Objective

Build the first production-capable version of **OmegaClaw Agent-as-a-Service (AaaS)**:
- non-custodial
- subscription-based
- ASI-token gated
- signal-first
- optional assisted execution
- modular enough to later support personalization, additional venues, and ASI:Chain integration

This implementation plan is intended for Codex to execute incrementally with clear module boundaries, acceptance criteria, and engineering constraints.

---

## Product Scope for This Build

### In Scope
- User authentication / session model
- Wallet connect
- ASI subscription gating
- Signal generation pipeline
- Signal feed UI + backend APIs
- Assisted execution flow
- Venue adapter abstraction
- Position read APIs
- Audit/event logging
- Admin/config controls
- Backtesting-ready persistence model

### Out of Scope
- Fully autonomous execution without user approval
- Custodial vaults
- Cross-chain bridge execution
- Full personalized portfolio management
- Revenue sharing / protocol rebate module
- On-chain performance attestations
- Native ASI:Chain settlement

---

## Guiding Principles

1. **Non-custodial first**
   - The system must not require custody of user assets.
   - The system must not store private keys.

2. **Signal-first architecture**
   - Strategy generation and signal delivery must remain usable even if execution modules are disabled.

3. **Adapter-driven execution**
   - Venue-specific logic must be isolated behind a common interface.

4. **Deterministic auditability**
   - Every signal, user action, execution request, and adapter response must be logged.

5. **Progressive rollout**
   - Build manual/signal mode first.
   - Then assisted execution.
   - Then semi-automation under explicit approval models.

6. **Configurable risk control**
   - Risk limits must be enforced centrally, not scattered inside adapters.

---

## Recommended Repository Structure

\`\`\`
omegaclaw-aaas/
  apps/
    web/
    api/
    worker/
  packages/
    core/
    strategy/
    risk/
    execution/
    adapters/
    subscriptions/
    config/
    db/
    types/
    ui/
    observability/
    test-utils/
  infra/
    docker/
    k8s/
    terraform/
  docs/
    architecture/
    runbooks/
    api/
  scripts/
\`\`\`

---

## Recommended Tech Stack

### Frontend
- Next.js
- TypeScript
- React
- wagmi / RainbowKit or equivalent wallet connection stack
- Tailwind for fast iteration

### Backend
- TypeScript
- Node.js
- Fastify or NestJS
- Background workers for signal generation and execution workflows

### Data
- PostgreSQL
- Redis for short-lived caching / queues if needed

### Smart Contracts
- Solidity
- Minimal subscription/payment contracts
- Optional EVM-compatible ASI payment support

### Observability
- Structured logs
- Metrics
- Error tracking
- Trace IDs propagated across services

---

## Implementation Phases

# Phase 0 — Foundation

## Goal
Set up the repo, shared types, basic deployment model, and engineering conventions.

## Tasks
- Create monorepo structure
- Configure TypeScript project references
- Set up linting, formatting, test runner
- Configure environment variable management
- Set up CI pipeline
- Add Dockerfiles for web, api, worker
- Create database migration framework
- Create shared domain types package
- Add standard error model and API response wrappers
- Add structured logging utilities

## Deliverables
- Working monorepo
- CI running lint + test
- Empty web/api/worker apps booting successfully
- Initial schema migration system in place

## Acceptance Criteria
- `pnpm install && pnpm build` succeeds from root
- All apps can start locally
- A single command can provision local dev stack
- CI blocks merges on lint/test failure

---

# Phase 1 — Domain Model and Core Contracts

## Goal
Define the system’s core entities and the subscription/payment layer.

## Core Domain Entities
- User
- Wallet
- SubscriptionPlan
- SubscriptionEntitlement
- Strategy
- StrategyVersion
- Signal
- SignalDelivery
- Venue
- ExecutionIntent
- ExecutionAttempt
- PositionSnapshot
- RiskProfile
- AuditEvent
- FeatureFlag

## Tasks
- Define shared TypeScript types
- Design DB schema
- Implement migrations
- Implement ASI subscription contract spec
- Build contract(s) for:
  - plan registration
  - subscription purchase / renewal
  - entitlement lookup
- Build off-chain entitlement sync service
- Implement signature verification for wallet ownership
- Map wallet addresses to app users

## Contract Design Guidance
Keep subscription contracts minimal:
- no unnecessary logic
- clear event emission
- upgrade path only if explicitly justified
- avoid embedding business logic that belongs off-chain

## Acceptance Criteria
- A user can connect a wallet and be identified
- Subscription plan data exists on-chain or in a clearly defined off-chain registry
- Subscription purchase event can be observed and synced
- Backend can resolve whether a user has active entitlement

---

# Phase 2 — Signal Pipeline v1

## Goal
Produce and deliver trading signals without execution yet.

## Signal Pipeline Requirements
- Pull market data from supported venues and/or market data providers
- Normalize market data
- Run strategy evaluation
- Emit normalized signals
- Persist signals
- Make signals visible to entitled users

## Tasks
- Implement market data ingestion service
- Build normalized market data schema
- Create strategy engine interface
- Create one baseline strategy implementation
- Add signal scoring / confidence output
- Add signal persistence
- Add signal delivery API
- Add frontend signal feed

## Signal Schema
Each signal should minimally include:
- signal ID
- venue
- instrument
- timestamp
- direction
- confidence
- entry reference
- invalidation level
- take profit target(s)
- strategy ID
- strategy version
- subscription tier visibility

## Acceptance Criteria
- New signals are generated and stored automatically
- Users with correct entitlement can read their allowed signals
- Users without entitlement cannot access restricted signals
- Signal history is queryable by strategy, instrument, and time range

---

# Phase 3 — Subscription Gating and Tiered Access

## Goal
Enforce plan-based access to strategies, latency, and features.

## Tier Model
Suggested initial tiers:
- Basic
- Pro
- Premium

## Example Differences
### Basic
- delayed signals
- limited instruments
- baseline strategy only

### Pro
- real-time signals
- multiple strategies
- more venues
- execution assist access

### Premium
- priority access
- advanced analytics
- configurable risk presets
- future personalization hooks

## Tasks
- Build plan/feature matrix
- Build middleware for entitlement enforcement
- Add UI gating
- Add subscription status dashboard
- Add plan upgrade/downgrade flows
- Add grace-period handling if required

## Acceptance Criteria
- Feature access is determined by entitlement
- Delayed vs real-time feeds can be enforced by tier
- Users can see why a feature is locked
- Backend authorization does not rely on frontend hiding alone

---

# Phase 4 — Execution Domain and Venue Adapter Framework

## Goal
Create a common execution abstraction for supported perp venues.

## Adapter Interface Requirements
Each adapter must support, where applicable:
- fetch market metadata
- fetch open positions
- fetch account state
- simulate or pre-validate order
- create execution payload
- submit order or signing request
- parse execution result
- normalize errors

## Tasks
- Define adapter interface
- Implement common execution domain objects
- Build error normalization layer
- Implement first adapter
- Implement mock adapter for tests
- Add adapter capability matrix
- Add per-venue config

## Design Constraints
- No venue-specific logic in controller layer
- Adapter methods must return normalized types
- All adapter responses must be logged with redaction where needed

## Acceptance Criteria
- A single execution service can call multiple venue adapters interchangeably
- Unsupported venue features fail explicitly, not implicitly
- Adapter tests prove consistent response normalization

---

# Phase 5 — Assisted Execution

## Goal
Allow users to approve and execute trade actions derived from signals using their own wallets/accounts.

## Supported Modes for This Phase
- Manual: user sees signal only
- Assisted: user receives pre-filled execution intent
- Semi-auto: optional later, do not fully implement in first assisted phase unless already trivial

## Assisted Execution Flow
1. User selects signal
2. Backend creates execution intent
3. Risk engine validates requested action
4. Venue adapter prepares order payload
5. User approves/signs
6. Execution attempt is submitted
7. Result is stored and shown

## Tasks
- Build execution intent creation API
- Build risk validation middleware
- Build venue-specific payload generation
- Add execution review UI
- Add execution status tracking
- Add retry/failure display
- Store execution attempts and results

## Acceptance Criteria
- User can initiate an execution from a signal
- Risk limits are checked before payload creation
- Execution attempts are visible in the dashboard
- Failures are captured with user-readable explanations

---

# Phase 6 — Risk Engine v1

## Goal
Enforce centralized guardrails on signal visibility and execution eligibility.

## Initial Risk Controls
- max leverage
- max notional per trade
- allowed instruments
- disallowed venues
- max concurrent positions
- cooldown after loss threshold
- signal confidence floor for execution assist
- per-tier restrictions

## Tasks
- Define risk policy schema
- Build risk evaluation engine
- Add account-state-aware checks where supported
- Add pre-execution validation hooks
- Add admin policy management
- Add policy audit logs

## Design Guidance
Risk decisions should return:
- allow / deny
- policy IDs triggered
- human-readable explanation
- machine-readable codes

## Acceptance Criteria
- Risk checks occur before execution payload generation
- Denied actions provide clear reasons
- Policy changes are auditable
- Risk engine can be tested independently of venue adapters

---

# Phase 7 — User Dashboard and UX Completion

## Goal
Ship a usable product surface for signal consumption and assisted trading.

## Core Views
- landing/product page
- wallet connect / account page
- subscription page
- signal feed
- signal detail
- execution review modal/page
- positions overview
- execution history
- subscription status
- settings / risk preferences placeholder

## UX Requirements
- clear status indicators
- clear locked/unlocked state
- confidence and risk displayed accessibly
- no dark patterns around execution
- prominent non-custodial disclosure

## Tasks
- Implement core pages
- Add loading/error states
- Add empty states
- Add wallet/network handling
- Add event-based refresh or polling
- Add copy for subscription and risk warnings

## Acceptance Criteria
- A new user can connect wallet, subscribe, view signals, and execute an assisted trade
- Locked features are clearly explained
- Core flows work on desktop and mobile-responsive layouts

---

# Phase 8 — Auditability, Logging, and Analytics

## Goal
Make the system explainable and operable.

## Required Logging Coverage
- signal generated
- signal updated/expired
- user opened signal
- execution intent created
- risk evaluation outcome
- adapter request started/completed/failed
- entitlement checks
- subscription events
- admin changes

## Tasks
- Create audit event schema
- Implement event writers across services
- Add request/trace correlation IDs
- Add metrics dashboards
- Add admin observability panel or internal dashboard
- Add replay/debug tooling for signal-to-execution flows

## Acceptance Criteria
- Every production signal has a traceable lineage
- Every execution attempt can be reconstructed from logs + DB state
- Operations team can identify adapter failures and degraded signal generation quickly

---

# Phase 9 — Admin and Configuration Layer

## Goal
Allow controlled operation without code changes for routine management.

## Admin Capabilities
- manage subscription plans
- enable/disable strategies
- enable/disable venues
- set signal tier visibility
- manage risk defaults
- feature flags
- emergency kill switch for execution

## Tasks
- Build protected admin APIs
- Build basic admin UI or internal control panel
- Add role-based access control
- Add change audit logs
- Add global execution disable switch
- Add per-adapter disable switch

## Acceptance Criteria
- Admin can disable execution globally without redeploy
- Admin can turn off a faulty strategy or venue
- All configuration changes are recorded

---

# Phase 10 — Testing, Hardening, and Release

## Goal
Prepare the first production release.

## Testing Requirements

### Unit Tests
- strategy engine outputs
- risk rules
- entitlement resolution
- adapter normalization
- execution intent creation

### Integration Tests
- wallet auth + subscription + signal access
- signal-to-execution flow
- adapter interaction against mocks/sandboxes

### End-to-End Tests
- connect wallet
- subscribe
- receive gated signal feed
- execute assisted trade
- inspect history

### Contract Tests
- subscription payment flow
- event emission
- entitlement sync assumptions

## Security Hardening
- dependency review
- secrets handling audit
- request signing verification
- replay protection where needed
- rate limiting
- abuse controls
- admin auth hardening

## Release Tasks
- finalize env configs
- production migrations
- observability dashboards
- incident runbook
- rollback plan
- staged rollout plan

## Acceptance Criteria
- End-to-end flows pass in staging
- Execution can be disabled without downtime
- No critical security issues remain open
- Runbooks exist for common incidents

---

## Detailed Module Breakdown

# Module A — Core Types Package

## Responsibilities
- canonical shared types
- enums
- API contracts
- validation schemas

## Must Include
- Signal
- Strategy
- ExecutionIntent
- ExecutionAttempt
- RiskDecision
- SubscriptionEntitlement
- VenueCapability

## Acceptance Criteria
- Backend and frontend import the same canonical domain definitions
- No duplicated domain models across apps

---

# Module B — Strategy Engine

## Responsibilities
- consume normalized market data
- generate signals
- version strategies
- annotate confidence and rationale

## Design Constraints
- strategies must be pluggable
- strategies must be versioned
- strategy output must be deterministic given same inputs where possible

## Acceptance Criteria
- at least one baseline strategy is implemented
- strategy output is persisted with version metadata

---

# Module C — Market Data Service

## Responsibilities
- ingest and normalize market data
- expose strategy-ready snapshots

## Design Constraints
- separate ingestion from strategy logic
- tolerate temporary venue/data outages
- cache intelligently

## Acceptance Criteria
- strategies do not fetch raw venue data directly
- stale data is detectable and surfaced

---

# Module D — Subscription Service

## Responsibilities
- sync on-chain or payment-derived subscription state
- expose entitlement checks

## Acceptance Criteria
- entitlement lookup is fast and cacheable
- payment events update user access reliably

---

# Module E — Execution Service

## Responsibilities
- convert signal into execution intent
- run risk checks
- route to venue adapter
- persist results

## Acceptance Criteria
- execution service operates through adapters only
- execution events are always stored

---

# Module F — Adapter Packages

## Responsibilities
- venue-specific account/order translations
- error normalization
- payload construction

## Acceptance Criteria
- adapters pass a shared conformance test suite
- venue quirks remain isolated within adapter packages

---

# Module G — Risk Engine

## Responsibilities
- enforce central policy
- produce explainable decisions

## Acceptance Criteria
- same input state returns same decision
- policies are configurable and testable

---

# Module H — Web App

## Responsibilities
- signal consumption UX
- subscription UX
- execution review UX

## Acceptance Criteria
- user can complete full journey from wallet connect to assisted execution

---

## Data Model Guidance

## Minimum Tables
- users
- wallets
- subscription_plans
- subscription_entitlements
- strategies
- strategy_versions
- signals
- signal_deliveries
- venues
- execution_intents
- execution_attempts
- position_snapshots
- risk_policies
- audit_events
- feature_flags
- admin_users

## Important Notes
- version strategy logic explicitly
- preserve immutable signal records
- avoid overwriting historical execution outcomes
- use append-heavy audit design

---

## API Surface Guidance

## Public/User APIs
- auth/session
- wallet verification
- subscription status
- signal feed
- signal detail
- execution intent creation
- execution status/history
- positions/account snapshots

## Internal/Admin APIs
- strategy controls
- venue controls
- risk policy controls
- feature flags
- plan controls
- audit inspection

## API Acceptance Criteria
- all routes typed end-to-end
- auth enforced centrally
- idempotency where appropriate for execution intent creation

---

## Smart Contract Guidance

## Minimal Contract Set
1. subscription/payment contract
2. optional registry contract for plans

## Requirements
- emit clean events
- make entitlement sync easy
- avoid complicated upgrade patterns unless necessary
- document assumptions for ASI token decimals, payment cadence, and renewal model

## Acceptance Criteria
- contract unit/integration tests cover payment lifecycle
- backend can reconstruct entitlement state from emitted events

---

## Security and Safety Requirements

## Must Have
- no private key storage
- strong wallet ownership verification
- rate limiting
- replay protection where relevant
- admin RBAC
- execution kill switch
- signed config changes for critical operations if desired
- secrets outside repo

## Optional but Recommended
- allowlist of instruments per phase
- restricted beta cohort support
- canary release support for strategies

---

## Operational Runbooks to Produce

Create markdown docs for:
- local development setup
- staging deployment
- production deployment
- subscription sync failure
- market data outage
- adapter outage
- signal generation degradation
- execution disable procedure
- rollback procedure

These docs are required before production launch.

---

## Codex Working Rules

Codex should follow these implementation rules:

1. Do not mix venue-specific logic into generic services.
2. Do not place business logic only in the frontend.
3. Do not hardcode subscription plan logic deep in service code.
4. Prefer typed domain models over ad hoc JSON blobs.
5. Prefer append-only audit records for critical events.
6. Keep strategy implementations separately testable.
7. Keep risk checks deterministic and centrally reusable.
8. Add tests with every module.
9. Add concise architecture notes when creating a new subsystem.
10. Avoid premature abstraction where only one implementation exists, except for venue adapters and strategies where abstraction is core to the design.

---

## Recommended Delivery Order for Codex

Codex should implement in this order:

1. monorepo foundation
2. shared types + DB schema
3. wallet auth/session
4. subscription contract + entitlement sync
5. signal pipeline v1
6. signal feed UI
7. tier gating
8. execution domain + mock adapter
9. first real adapter
10. assisted execution UI/API
11. risk engine
12. audit/observability
13. admin controls
14. test hardening
15. release preparation

---

## Milestone Acceptance Summary

### Milestone 1 — Foundation Complete
- repo boots
- CI works
- DB migrations work

### Milestone 2 — Subscription + Access Complete
- wallet connect works
- ASI payment/entitlement works
- feature gating works

### Milestone 3 — Signal Product Complete
- signals generate automatically
- users can consume them by tier

### Milestone 4 — Assisted Execution Complete
- user can act on a signal through supported venue flow

### Milestone 5 — Production Readiness Complete
- logs, metrics, admin controls, runbooks, tests, and rollback procedures exist

---

## Final Build Target

The final result of this implementation plan should be a deployable OmegaClaw AaaS platform where:

- users connect their own wallets
- users subscribe using ASI
- the system generates tiered AI-driven trading signals
- entitled users can review and act on signals
- supported venues can be accessed through a unified adapter layer
- every critical event is auditable
- the architecture is ready for later expansion into personalization, protocol integrations, and ASI:Chain-native settlement
