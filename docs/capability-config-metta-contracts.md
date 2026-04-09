# MeTTa Capability Config Contracts

Backend implementation file:

- `/home/purplezky/work/takopi/mettaclaw/src/capability_config.metta`

This MeTTa module implements the versioned capability config system.

## Data Shapes

Registry entry:

```metta
(impl <capabilityType> <implementationId> <latestConfigSchemaVersion>)
```

Config record (persisted in `&capcfg_records`):

```metta
(record <capabilityType> <implementationId> <configSchemaVersion> <configList>)
```

Config list item:

```metta
(cfg <key> <value>)
```

Snapshot (persisted in `&capcfg_snapshots`):

```metta
(snapshot <snapshotId> <capabilityType> <implementationId> <configSchemaVersion> <configList> <reason>)
```

Schema source:

```metta
(schema-source <version> <title> <description> <fields>)
```

Schema runtime (compiled from source):

```metta
(schema-runtime <version> <title> <description> <compiledFields>)
```

Field source/runtime:

```metta
(sfield <name> <type> <required> <secret> <label> <description> <default> <enum> <min> <max>)
(rfield <name> <type> <required> <secret> <label> <description> <default> <enum> <min> <max>)
```

## Core APIs

Registry and discovery:

- `(capcfg-register-implementation $capabilityType $implementationId $latest)`
- `(capcfg-is-registered $capabilityType $implementationId)`
- `(capcfg-latest-version $capabilityType $implementationId)`
- `(capcfg-list-registered)`

Record operations:

- `(capcfg-get-record $capabilityType $implementationId)`
- `(capcfg-put-record $capabilityType $implementationId $version $config)`
- `(capcfg-ensure-record $capabilityType $implementationId)`
- `(capcfg-reset-default $capabilityType $implementationId)`
- `(capcfg-list-records)`

Migration and upgrade:

- `(capcfg-migration-reachable $capabilityType $implementationId $fromVersion $toVersion)`
- `(capcfg-build-migration-chain $capabilityType $implementationId $fromVersion $toVersion)`
- `(capcfg-apply-migration-chain $config $chain)`
- `(capcfg-upgrade-to-latest $capabilityType $implementationId)`

Snapshot and rollback:

- `(capcfg-create-snapshot $capabilityType $implementationId $reason)`
- `(capcfg-rollback $capabilityType $implementationId $snapshotId)`
  - pass `""` snapshotId to rollback to latest snapshot
- `(capcfg-list-snapshots)`

Schema compilation and validation:

- `(capcfg-schema-source $capabilityType $implementationId $version)`
- `(capcfg-schema-runtime $capabilityType $implementationId $version)`
- `(capcfg-compile-schema-source $schemaSource)`
- `(capcfg-validate-config $capabilityType $implementationId $version $config)`

Runtime state reset:

- `(capcfg-reset-all-runtime-state)`

## Built-in Implementations

Registered at load time via `(capcfg-register-builtins)`:

- `("llm", "openai")`, latest `"1.2.0"`
- `("llm", "ollama")`, latest `"1.1.0"`
- `("channel", "telegram")`, latest `"1.2.0"`

## Adjacent Migrations

OpenAI:

- `1.0.0 -> 1.1.0`: set `timeoutMs` if missing
- `1.1.0 -> 1.2.0`: set `baseUrl`, `maxTokens` if missing

Ollama:

- `1.0.0 -> 1.1.0`: set `keepAlive`, `contextWindow` if missing

Telegram:

- `1.0.0 -> 1.1.0`: set `disableWebPreview` if missing
- `1.1.0 -> 1.2.0`: set `allowedUserIds` if missing

## Validation Rules

Validation is schema-driven in MeTTa:

- required field presence
- type checks (`string`, `number`, `boolean`) via helper bridge
- enum membership
- numeric min/max checks

Validation helper bridge functions live in:

- `/home/purplezky/work/takopi/mettaclaw/src/helper.py`
  - `capcfg_is_string`
  - `capcfg_is_number`
  - `capcfg_is_boolean`
  - `capcfg_number_gte`
  - `capcfg_number_lte`

## Behavior Guarantees

- chained adjacent migrations for upgrades
- snapshot creation before upgrade
- rollback to snapshot on failed validation after migration
- reset-to-default writes latest declared default config
- schemas are declared in MeTTa source and compiled to runtime schema in MeTTa
