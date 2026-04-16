# OmegaClaw

<p align="center">
  <img src="./omegaclaw-logo-SoD_g_nX.png" alt="OmegaClaw logo" width="220" />
</p>



---

## Overview

OmegaClaw is an agentic AI system implemented in **MeTTa**.

Beyond basic tool use, it features **embedding-based long-term memory** represented entirely in **MeTTa AtomSpace** format.

Long-term memory is deliberately maintained by the agent through:

- `(remember string)` for adding memory items
- `(query string)` for querying related memories
- `(episodes time)` for retrieving episodes around a point in time

Additionally the agent has an episodic trace for observations, tool usage record, and self-created working working memory items:

- `(pin string)` for adding a message to itself to its episodic trace

The agent can follow multistep operations effectively by pinning, and learn and apply **new skills** and **knowledge** through the use of memory items.

In addition, an initial set of **OpenClaw-like tools** is implemented, including:

- web search
- file modification
- communication channels
- access to the operating system shell and its associated tools

Simplicity of design, ease of prototyping, ease of extension, and transparent implementation in MeTTa were the primary design criteria.

The lean agent core comprises approximately **200 lines of code**.

---

## Special Features

### Token-efficient agentic loop

OmegaClaw uses a **token-efficient agentic loop**, enabling low-cost long-term operation and embodiment in domains that require real-time learning and decision-making.

### Flexible memory representation

The agent can learn to represent its memories in different ways, including forms that allow other Hyperon components to operate on the same memories within the same AtomSpace. Each memory item is stored as a triplet (timestamp, atom, embedding) yet the agent remains flexible in choosing the specific representation. Consequently, the agent is not hardcoded to any particular memory representation, and different formats can co-exist in the same atom space.

Each memory item is stored as a triplet:

`(timestamp, atom, embedding)`

---

## Quick Start - IRC Channel

Requirement: Docker

OmegaClaw can be installed and started with:
```bash
curl -fsSL https://raw.githubusercontent.com/asi-alliance/OmegaClaw-Core/refs/heads/main/scripts/omegaclaw_setup.sh | bash -s -- singularitynet/omegaclaw:latest
```
When prompted, enter your OpenAI API key and a unique IRC channel name, then interact with your OmegaClaw at [webchat.quakenet.org](https://webchat.quakenet.org) or any IRC portal. 

### Channel authentication

At startup, the setup script prints a **one-time secret**.

To activate message handling, send this command in your channel exactly once:

```text
auth <one-time-secret>
```

The first user who sends the correct secret becomes the authenticated user.
All messages from other users are silently ignored.

When done interacting with your OmegaClaw, please use these commands as needed:

| Action | Command |
|--------|---------|
| Stop OmegaClaw | `docker stop omegaclaw` |
| Restart OmegaClaw | `docker start omegaclaw` |
| View logs | `docker logs -f omegaclaw` |

Your OmegaClaw will retain its memory for subsequent restarts.

---

## Experimental: USDC Yield Migration MVP Dry-Run

A standalone scaffold for the DeFi USDC migration MVP is available under `src/defi_usdc_mvp/`.

Run an emit-path dry run:

```bash
python3 scripts/defi_usdc_mvp_dryrun.py \
  --fixture fixtures/defi_usdc_mvp/scenario_emit_migrate.json \
  --config fixtures/defi_usdc_mvp/policy_config.json \
  --pretty
```

Run a deny-path dry run:

```bash
python3 scripts/defi_usdc_mvp_dryrun.py \
  --fixture fixtures/defi_usdc_mvp/scenario_deny_policy.json \
  --config fixtures/defi_usdc_mvp/policy_config.json \
  --pretty
```

Run a bridge-risk deny dry run:

```bash
python3 scripts/defi_usdc_mvp_dryrun.py \
  --fixture fixtures/defi_usdc_mvp/scenario_bridge_risk_deny.json \
  --config fixtures/defi_usdc_mvp/policy_config.json \
  --pretty
```

Run current unit tests:

```bash
python3 -m unittest tests.defi_usdc_mvp.test_pipeline tests.defi_usdc_mvp.test_replay tests.defi_usdc_mvp.test_schema_validation tests.defi_usdc_mvp.test_go_nogo tests.defi_usdc_mvp.test_reporting tests.defi_usdc_mvp.test_live_adapters tests.defi_usdc_mvp.test_live_pipeline tests.defi_usdc_mvp.test_live_config_loading -v
```

Run live-source dry run (using `file://` recorded API payloads in this repo):

```bash
python3 scripts/defi_usdc_mvp_live_snapshot.py \
  --context fixtures/defi_usdc_mvp/live_context.json \
  --live-config fixtures/defi_usdc_mvp/live_sources_config.example.json \
  --config fixtures/defi_usdc_mvp/policy_config.json \
  --now 1712790050 \
  --pretty
```

Live source config supports environment references for secrets:

- `env:VAR_NAME` to replace an entire string field from environment
- `${VAR_NAME}` interpolation inside URL/header strings

Run a live canary dry run with real APY provider (DefiLlama) plus recorded safety/quote/gas feeds:

```bash
python3 scripts/defi_usdc_mvp_live_snapshot.py \
  --context fixtures/defi_usdc_mvp/live_context_canary.json \
  --live-config fixtures/defi_usdc_mvp/live_sources_config.canary_real_apy.json \
  --config fixtures/defi_usdc_mvp/policy_config_canary.json \
  --pretty
```

Run a live canary dry run with real APY + dynamic risk fusion (DefiLlama + L2BEAT + Circle status):

```bash
python3 scripts/defi_usdc_mvp_live_snapshot.py \
  --context fixtures/defi_usdc_mvp/live_context_canary.json \
  --live-config fixtures/defi_usdc_mvp/live_sources_config.canary_real_apy_risk.json \
  --config fixtures/defi_usdc_mvp/policy_config_canary.json \
  --pretty
```

Run fixture replay summary:

```bash
python3 scripts/defi_usdc_mvp_replay.py \
  --fixtures-dir fixtures/defi_usdc_mvp \
  --config fixtures/defi_usdc_mvp/policy_config.json \
  --pretty
```

Run canary policy replay (low notional + always manual approval):

```bash
python3 scripts/defi_usdc_mvp_replay.py \
  --fixtures-dir fixtures/defi_usdc_mvp \
  --config fixtures/defi_usdc_mvp/policy_config_canary.json \
  --pretty
```

Operator runbook:

- `docs/usdc_yield_migration_operator_runbook.md`
- Live API sourcing plan: `docs/live_api_fact_sourcing_implementation_plan.md`

Go/No-Go readiness evaluation:

```bash
python3 scripts/defi_usdc_mvp_go_nogo.py \
  --fixtures-dir fixtures/defi_usdc_mvp \
  --config fixtures/defi_usdc_mvp/policy_config.json \
  --pretty
```

Generate markdown report:

```bash
python3 scripts/defi_usdc_mvp_report.py \
  --fixtures-dir fixtures/defi_usdc_mvp \
  --config fixtures/defi_usdc_mvp/policy_config.json \
  --out docs/usdc_yield_migration_mvp_report.md \
  --pretty
```
