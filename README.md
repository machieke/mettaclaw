## MeTTaClaw

<img width="362" alt="image" src="https://github.com/user-attachments/assets/197d745f-1562-4d31-88c2-b813a56ccbf1" />

An agentic AI system implemented in MeTTa, guided by the MeTTaClaw proposal and an agent core inspired by Nanobot.
Beyond basic tool use, it features embedding-based long-term memory represented entirely in MeTTa AtomSpace format.

Long-term memory is deliberately maintained by the agent via `(remember string)` for adding memory items and `(query string)` for querying related memories.
The agent can learn and apply new skills and declarative knowledge through the use of memory items.

In addition, an initial set of OpenClaw-like tools is implemented, including web search, file modification, communication channels, and access to the operating system shell and its associated tools.

Simplicity of design, ease of prototyping, ease of extension, and transparent implementation in MeTTa were the primary design criteria.
The agent core comprises approximately 200 lines of code.

**Special Features**

- MeTTaClaw uses a token-efficient agentic loop, enabling low-cost long-term operation and embodiment in domains that require real-time learning and decision-making.

- The agent can learn to represent its memories in different ways, including such that allow other Hyperon components to operate on the same memories within the same Atomspace. Each memory item is stored as a triplet `(timestamp, atom, embedding)`, while the agent remains flexible in choosing the representation for the atom itself. Consequently, the agent is not hardcoded to any particular memory representation, and different formats can co-exist in the same atom space.

The following example demonstrates learning and decision-making in a textually represented grid-world environment adapted from [NACE](https://github.com/patham9/NACE):

![mettaclaw_in_nace_world](https://github.com/user-attachments/assets/c6c01839-234d-4505-baf6-4f2f3787c7b9)


This project also aims to explore the potential of Agentic Physical AI, a ROS2 package for mobile robots with manipulators is underway.

**Installation**

First, get [SWI-Prolog](https://www.swi-prolog.org/). Then:

```
git clone https://github.com/trueagi-io/PeTTa
cd PeTTa
mkdir -p repos && git clone https://github.com/patham9/mettaclaw repos/mettaclaw
```

**Usage**

Run the system via the following command which ensures the system is started from the root folder of PeTTa:

```
cp repos/mettaclaw/run.metta ./
OPENAI_API_KEY=... sh run.sh run.metta
```

**Channel hardening options**

When `commchannel=irc`, startup prompts include:

- `IRC_allowed_nicks`: comma-separated trusted nicknames.
- `IRC_require_prefix`: required message prefix (default `!`).
- `IRC_shared_secret`: optional shared token required at message start.

Only messages sent to the configured channel are accepted.  
Only allowlisted nicknames are accepted; all other senders are ignored.
If `IRC_allowed_nicks` is empty, no IRC sender is accepted (fail-closed).

When `commchannel` is set to Mattermost, startup prompts include:

- `MM_allowed_users`: comma-separated trusted users (user id, username, or display name).
- `MM_require_prefix`: required message prefix (default `!`).
- `MM_shared_secret`: optional shared token required at message start.

Only posts in the configured Mattermost channel are considered.  
Only allowlisted users are accepted; all other senders are ignored.
If `MM_allowed_users` is empty, no Mattermost sender is accepted (fail-closed).

**Minimal EVM DeFi skill (opt-in)**

The repository includes a minimal EVM trading skill module with intent-based execution:

- `evm-balance tokenSymbol`
- `evm-quote tokenIn tokenOut amountInWei`
- `evm-prepare-swap tokenIn tokenOut amountInWei maxSlippageBps`
- `evm-confirm-swap intentId`
- `gmx-prepare-order market side collateralSymbol collateralAmountWei leverageX maxSlippageBps`
- `gains-prepare-trade pair side collateralSymbol collateralAmountWei leverageX maxSlippageBps`
- `dydx-prepare-order market side size price maxSlippageBps`
- `hyperliquid-prepare-order market side collateralSymbol collateralAmountWei leverageX maxSlippageBps`
- `aster-prepare-order market side collateralSymbol collateralAmountWei leverageX maxSlippageBps`
- `lighter-prepare-order market side size price maxSlippageBps`
- `perp-confirm-intent intentId`
- `aave-prepare-supply assetSymbol amountWei`
- `aave-prepare-borrow assetSymbol amountWei rateMode`
- `morpho-prepare-supply assetSymbol amountWei marketId`
- `morpho-prepare-borrow assetSymbol amountWei marketId maxRateBps`
- `lending-confirm-intent intentId`

Security defaults:

- `EVM_MODE=paper` by default (no live transaction submission).
- strict token allowlist via `EVM_ALLOWLIST_JSON`.
- max slippage and max trade size policy checks.
- per-hour trade rate limiting.
- intent TTL required before confirmation.
- GMX/Gains/dYdX commands are intent-based and default to paper execution.
- Hyperliquid/Aster/Lighter perp commands are intent-based and default to paper execution.
- Aave/Morpho lending commands are intent-based and default to paper execution.

Recommended environment variables:

- `EVM_MODE` = `paper` or `live`
- `EVM_CHAIN_ID` (for example `1`, `8453`, `137`, `42161`)
- `EVM_RPC_URL`
- `EVM_WALLET_ADDRESS`
- `EVM_PRIVATE_KEY` (required for `live`)
- `EVM_ALLOWLIST_JSON` (example: `{"USDC":"0xa0b8...","WETH":"0xC02a..."}`)
- `EVM_MAX_SLIPPAGE_BPS` (example: `100`)
- `EVM_MAX_TRADE_WEI` (example: `1000000000000000000`)
- `EVM_MAX_LEVERAGE_X` (example: `25`)
- `GMX_MAX_LEVERAGE_X` (optional override)
- `GAINS_MAX_LEVERAGE_X` (optional override)
- `DYDX_MAX_NOTIONAL_USD` (example: `10000`)
- `HYPERLIQUID_MAX_LEVERAGE_X` (optional override)
- `ASTER_MAX_LEVERAGE_X` (optional override)
- `LIGHTER_MAX_NOTIONAL_USD` (example: `10000`)
- `LENDING_MAX_SUPPLY_WEI` (defaults to `EVM_MAX_TRADE_WEI`)
- `LENDING_MAX_BORROW_WEI` (defaults to `EVM_MAX_TRADE_WEI`)
- `EVM_INTENT_TTL_SECONDS` (example: `120`)
- `EVM_MAX_TRADES_PER_HOUR` (example: `3`)
- `ZEROX_API_KEY` (optional)
- `ZEROX_TIMEOUT_SECONDS` (default `20`)
- `EVM_INCLUDED_SOURCES` (default `Uniswap_V3`)
- `GMX_ADAPTER_URL` (protocol adapter base URL, expects `/prepare` and `/confirm`)
- `GAINS_ADAPTER_URL` (protocol adapter base URL, expects `/prepare` and `/confirm`)
- `DYDX_ADAPTER_URL` (protocol adapter base URL, expects `/prepare` and `/confirm`)
- `HYPERLIQUID_ADAPTER_URL` (protocol adapter base URL, expects `/prepare` and `/confirm`)
- `ASTER_ADAPTER_URL` (protocol adapter base URL, expects `/prepare` and `/confirm`)
- `LIGHTER_ADAPTER_URL` (protocol adapter base URL, expects `/prepare` and `/confirm`)
- `AAVE_ADAPTER_URL` (protocol adapter base URL, expects `/prepare` and `/confirm`)
- `MORPHO_ADAPTER_URL` (protocol adapter base URL, expects `/prepare` and `/confirm`)
- `PROTOCOL_ADAPTER_API_KEY` (optional bearer token)
- `ADAPTER_TIMEOUT_SECONDS` (default `20`)

**Auto-install/run**

Alternatively, if PeTTa is already installed and the latest version pulled (v1.0.2 or latest commit), then, running the following MeTTa file from the root folder, installs and runs MeTTaClaw (assuming OPENAI_API_KEY is set):

```
!(import! &self (library lib_import))
!(git-import! "https://github.com/patham9/mettaclaw.git")
!(import! &self (library mettaclaw lib_mettaclaw))

!(mettaclaw)
```

**Illustrations**

Long-Term Memory Recall:

<img width="638" height="125" alt="image" src="https://github.com/user-attachments/assets/0d4817ed-e743-4e44-8bd4-a10e27ea6380" />

Tool use:

<img width="1323" height="188" alt="image" src="https://github.com/user-attachments/assets/18ef19c4-010a-4c94-84ce-bb49277dccfc" />

Shell output of the actual invocation of the generated MeTTa code:

<img width="416" height="486" alt="image" src="https://github.com/user-attachments/assets/f5b27205-cdb2-47e7-821a-ffd93b3dd7c6" />

System also added it into its Atom Space storage (embedding vector omitted):

<img width="379" height="69" alt="image" src="https://github.com/user-attachments/assets/6aa59deb-33b4-42b9-a535-ae153b4b7a18" />

## OmegaClaw AaaS (Phase Execution)

This repository now also includes a Python implementation of the OmegaClaw AaaS plan:

- core service package: `omegaclaw_aaas/`
- runnable API server: `apps/api/server.py`
- minimal dashboard UI: `apps/web/index.html`
- runnable signal worker: `apps/worker/signal_worker.py`
- runnable execution queue worker: `apps/worker/execution_worker.py`
- subscription contract artifacts: `contracts/`
- replay script for subscription events: `scripts/replay_subscription_events.py`
- replay script for audit trace lineage: `scripts/replay_trace_lineage.py`
- phase execution log: `OmegaClaw-AaaS_PHASE_EXECUTION_LOG.md`

Run:

```
python3 apps/api/server.py --host 127.0.0.1 --port 8080
```

Then open:

```
http://127.0.0.1:8080/
```
