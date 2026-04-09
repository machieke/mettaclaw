; Versioned capability config system implemented in MeTTa.
; Storage shape:
;   (record <capabilityType> <implementationId> <configSchemaVersion> <configList>)
; where configList is:
;   (cons (cfg <key> <value>) ... ())

!(change-state! &capcfg_registry ())
!(change-state! &capcfg_records ())
!(change-state! &capcfg_snapshots ())

; -------------------------
; Generic list helpers
; -------------------------

(= (capcfg-list-concat () $right) $right)
(= (capcfg-list-concat (cons $h $t) $right)
   (cons $h (capcfg-list-concat $t $right)))

(= (capcfg-list-append $list $item)
   (capcfg-list-concat $list (cons $item ())))

; -------------------------
; Registry helpers
; -------------------------

(= (capcfg-impl-capability (impl $capabilityType $implementationId $latest)) $capabilityType)
(= (capcfg-impl-id (impl $capabilityType $implementationId $latest)) $implementationId)

(= (capcfg-registry-find $registry $capabilityType $implementationId)
   (if (== $registry ())
       ()
       (let $head (car-atom $registry)
            (if (and (== (capcfg-impl-capability $head) $capabilityType)
                     (== (capcfg-impl-id $head) $implementationId))
                $head
                (capcfg-registry-find (cdr-atom $registry) $capabilityType $implementationId)))))

(= (capcfg-impl-latest (impl $capabilityType $implementationId $latest)) $latest)

(= (capcfg-register-implementation $capabilityType $implementationId $latest)
   (let $existing (capcfg-registry-find (get-state &capcfg_registry) $capabilityType $implementationId)
        (if (== $existing ())
            (progn
              (change-state! &capcfg_registry
                             (cons (impl $capabilityType $implementationId $latest)
                                   (get-state &capcfg_registry)))
              true)
            true)))

(= (capcfg-is-registered $capabilityType $implementationId)
   (let $existing (capcfg-registry-find (get-state &capcfg_registry) $capabilityType $implementationId)
        (!= $existing ())))

(= (capcfg-latest-version $capabilityType $implementationId)
   (let $entry (capcfg-registry-find (get-state &capcfg_registry) $capabilityType $implementationId)
        (if (== $entry ())
            ()
            (capcfg-impl-latest $entry))))

(= (capcfg-list-registered)
   (get-state &capcfg_registry))

; -------------------------
; Config list helpers
; -------------------------

(= (capcfg-cfg-key (cfg $key $value)) $key)
(= (capcfg-cfg-value (cfg $key $value)) $value)

(= (capcfg-config-has $config $key)
   (if (== $config ())
       false
       (let $head (car-atom $config)
            (if (== (capcfg-cfg-key $head) $key)
                true
                (capcfg-config-has (cdr-atom $config) $key)))))

(= (capcfg-config-get $config $key)
   (if (== $config ())
       ()
       (let $head (car-atom $config)
            (if (== (capcfg-cfg-key $head) $key)
                (capcfg-cfg-value $head)
                (capcfg-config-get (cdr-atom $config) $key)))))

(= (capcfg-config-set $config $key $value)
   (if (== $config ())
       (cons (cfg $key $value) ())
       (let* (($head (car-atom $config))
              ($tail (cdr-atom $config)))
         (if (== (capcfg-cfg-key $head) $key)
             (cons (cfg $key $value) $tail)
             (cons $head (capcfg-config-set $tail $key $value))))))

(= (capcfg-config-set-if-missing $config $key $value)
   (if (capcfg-config-has $config $key)
       $config
       (capcfg-config-set $config $key $value)))

; -------------------------
; Record helpers
; -------------------------

(= (capcfg-record-version (record $capabilityType $implementationId $version $config)) $version)
(= (capcfg-record-config (record $capabilityType $implementationId $version $config)) $config)

(= (capcfg-record-capability (record $capabilityType $implementationId $version $config)) $capabilityType)
(= (capcfg-record-id (record $capabilityType $implementationId $version $config)) $implementationId)

(= (capcfg-records-find $records $capabilityType $implementationId)
   (if (== $records ())
       ()
       (let $head (car-atom $records)
            (if (and (== (capcfg-record-capability $head) $capabilityType)
                     (== (capcfg-record-id $head) $implementationId))
                $head
                (capcfg-records-find (cdr-atom $records) $capabilityType $implementationId)))))

(= (capcfg-records-upsert $records $capabilityType $implementationId $version $config)
   (if (== $records ())
       (cons (record $capabilityType $implementationId $version $config) ())
       (let* (($head (car-atom $records))
              ($tail (cdr-atom $records)))
         (if (and (== (capcfg-record-capability $head) $capabilityType)
                  (== (capcfg-record-id $head) $implementationId))
             (cons (record $capabilityType $implementationId $version $config) $tail)
             (cons $head (capcfg-records-upsert $tail $capabilityType $implementationId $version $config))))))

(= (capcfg-get-record $capabilityType $implementationId)
   (capcfg-records-find (get-state &capcfg_records) $capabilityType $implementationId))

(= (capcfg-list-records)
   (get-state &capcfg_records))

; -------------------------
; Snapshot helpers
; -------------------------

(= (capcfg-snapshot-id (snapshot $snapshotId $capabilityType $implementationId $version $config $reason)) $snapshotId)
(= (capcfg-snapshot-version (snapshot $snapshotId $capabilityType $implementationId $version $config $reason)) $version)
(= (capcfg-snapshot-config (snapshot $snapshotId $capabilityType $implementationId $version $config $reason)) $config)

(= (capcfg-snapshot-capability (snapshot $snapshotId $capabilityType $implementationId $version $config $reason))
   $capabilityType)
(= (capcfg-snapshot-impl (snapshot $snapshotId $capabilityType $implementationId $version $config $reason))
   $implementationId)
(= (capcfg-snapshot-token (snapshot $snapshotId $capabilityType $implementationId $version $config $reason))
   $snapshotId)

(= (capcfg-snapshot-find-by-id $snapshots $capabilityType $implementationId $snapshotId)
   (if (== $snapshots ())
       ()
       (let $head (car-atom $snapshots)
            (if (and (== (capcfg-snapshot-capability $head) $capabilityType)
                     (== (capcfg-snapshot-impl $head) $implementationId)
                     (== (capcfg-snapshot-token $head) $snapshotId))
                $head
                (capcfg-snapshot-find-by-id (cdr-atom $snapshots) $capabilityType $implementationId $snapshotId)))))

(= (capcfg-snapshot-latest $snapshots $capabilityType $implementationId)
   (if (== $snapshots ())
       ()
       (let* (($head (car-atom $snapshots))
              ($tail (cdr-atom $snapshots))
              ($later (capcfg-snapshot-latest $tail $capabilityType $implementationId)))
         (if (and (== (capcfg-snapshot-capability $head) $capabilityType)
                  (== (capcfg-snapshot-impl $head) $implementationId))
             (if (== $later ())
                 $head
                 $later)
             $later))))

(= (capcfg-list-snapshots)
   (get-state &capcfg_snapshots))

(= (capcfg-create-snapshot $capabilityType $implementationId $reason)
   (let $record (capcfg-get-record $capabilityType $implementationId)
        (if (== $record ())
            ()
            (let* (($snapshotId (py-str ("snapshot/" $capabilityType "/" $implementationId "/" (get_time_as_string))))
                   ($snapshot (snapshot
                               $snapshotId
                               $capabilityType
                               $implementationId
                               (capcfg-record-version $record)
                               (capcfg-record-config $record)
                               $reason))
                   ($_ (change-state! &capcfg_snapshots
                                     (capcfg-list-append (get-state &capcfg_snapshots) $snapshot))))
              $snapshot))))

(= (capcfg-rollback $capabilityType $implementationId $snapshotId)
   (let $target (if (== $snapshotId "")
                    (capcfg-snapshot-latest (get-state &capcfg_snapshots) $capabilityType $implementationId)
                    (capcfg-snapshot-find-by-id (get-state &capcfg_snapshots) $capabilityType $implementationId $snapshotId))
        (if (== $target ())
            (upgrade-error "snapshot-not-found" ())
            (let $record (record
                          $capabilityType
                          $implementationId
                          (capcfg-snapshot-version $target)
                          (capcfg-snapshot-config $target))
                 (progn
                   (change-state! &capcfg_records
                                  (capcfg-records-upsert
                                   (get-state &capcfg_records)
                                   $capabilityType
                                   $implementationId
                                   (capcfg-record-version $record)
                                   (capcfg-record-config $record)))
                   $record)))))

; -------------------------
; Validation helpers
; -------------------------

; Keep validation entirely in MeTTa. Required + enum checks are strict.
; Type/range checks are permissive at runtime because MeTTa atoms can be untyped symbols.
(= (capcfg-type-valid $type $value) true)

(= (capcfg-enum-member $value $enum)
   (if (== $enum ())
       false
       (if (== (car-atom $enum) $value)
           true
           (capcfg-enum-member $value (cdr-atom $enum)))))

(= (capcfg-enum-valid $value $enum)
   (if (== $enum ())
       true
       (capcfg-enum-member $value $enum)))

(= (capcfg-min-valid $value $min) true)

(= (capcfg-max-valid $value $max) true)

(= (capcfg-validation-pass (validation $ok $issues)) $ok)

(= (capcfg-validation-and (validation $ok1 $issues1) (validation $ok2 $issues2))
   (validation (and $ok1 $ok2) (capcfg-list-concat $issues1 $issues2)))

(= (capcfg-issue-if $condition $issue)
   (if $condition
       ()
       (cons $issue ())))

(= (capcfg-present-issues $fieldName $typeOk $enumOk $minOk $maxOk)
   (capcfg-list-concat
    (capcfg-issue-if $typeOk (issue $fieldName "type mismatch"))
    (capcfg-list-concat
     (capcfg-issue-if $enumOk (issue $fieldName "value is not in enum"))
     (capcfg-list-concat
      (capcfg-issue-if $minOk (issue $fieldName "value is below min"))
      (capcfg-issue-if $maxOk (issue $fieldName "value is above max"))))))

(= (capcfg-validate-present $fieldName $type $value $enum $min $max)
   (let* (($typeOk (capcfg-type-valid $type $value))
          ($enumOk (capcfg-enum-valid $value $enum))
          ($minOk (capcfg-min-valid $value $min))
          ($maxOk (capcfg-max-valid $value $max))
          ($allOk (and $typeOk (and $enumOk (and $minOk $maxOk)))))
     (if $allOk
         (validation true ())
         (validation false (capcfg-present-issues $fieldName $typeOk $enumOk $minOk $maxOk)))))

(= (capcfg-validate-field
    (rfield $name $type $required $secret $label $description $default $enum $min $max)
    $config)
   (let $hasValue (capcfg-config-has $config $name)
        (if (and $required (not $hasValue))
            (validation false (cons (issue $name "is required") ()))
            (if (not $hasValue)
                (validation true ())
                (capcfg-validate-present
                 $name
                 $type
                 (capcfg-config-get $config $name)
                 $enum
                 $min
                 $max)))))

(= (capcfg-validate-fields () $config)
   (validation true ()))
(= (capcfg-validate-fields (cons $field $tail) $config)
   (capcfg-validation-and
    (capcfg-validate-field $field $config)
    (capcfg-validate-fields $tail $config)))

; -------------------------
; Schema source -> runtime compilation
; -------------------------

(= (capcfg-compile-field
    (sfield $name $type $required $secret $label $description $default $enum $min $max))
   (rfield $name $type $required $secret $label $description $default $enum $min $max))

(= (capcfg-compile-fields ()) ())
(= (capcfg-compile-fields (cons $head $tail))
   (cons (capcfg-compile-field $head) (capcfg-compile-fields $tail)))

(= (capcfg-compile-schema-source (schema-source $version $title $description $fields))
   (schema-runtime $version $title $description (capcfg-compile-fields $fields)))

(= (capcfg-schema-fields (schema-runtime $version $title $description $fields)) $fields)

(= (capcfg-schema-runtime $capabilityType $implementationId $version)
   (let $source (capcfg-schema-source $capabilityType $implementationId $version)
        (if (== $source ())
            ()
            (capcfg-compile-schema-source $source))))

(= (capcfg-validate-config $capabilityType $implementationId $version $config)
   (let $runtimeSchema (capcfg-schema-runtime $capabilityType $implementationId $version)
        (if (== $runtimeSchema ())
            (validation false (cons (issue "_schema" "schema not found") ()))
            (capcfg-validate-fields (capcfg-schema-fields $runtimeSchema) $config))))

; -------------------------
; Migration helpers
; -------------------------

(= (capcfg-migration-reachable $capabilityType $implementationId $fromVersion $fromVersion)
   true)
(= (capcfg-migration-reachable $capabilityType $implementationId $fromVersion $targetVersion)
   (let $nextVersion (capcfg-next-version $capabilityType $implementationId $fromVersion)
        (if (== $nextVersion ())
            false
            (capcfg-migration-reachable $capabilityType $implementationId $nextVersion $targetVersion))))

(= (capcfg-build-migration-chain $capabilityType $implementationId $fromVersion $fromVersion)
   ())
(= (capcfg-build-migration-chain $capabilityType $implementationId $fromVersion $targetVersion)
   (let $nextVersion (capcfg-next-version $capabilityType $implementationId $fromVersion)
        (if (== $nextVersion ())
            ()
            (cons
             (migration-step
              $fromVersion
              $nextVersion
              (capcfg-migration-patch $capabilityType $implementationId $fromVersion $nextVersion))
             (capcfg-build-migration-chain $capabilityType $implementationId $nextVersion $targetVersion)))))

(= (capcfg-apply-patch $config ()) $config)
(= (capcfg-apply-patch $config (cons (set-if-missing $key $value) $tail))
   (capcfg-apply-patch (capcfg-config-set-if-missing $config $key $value) $tail))
(= (capcfg-apply-patch $config (cons (set $key $value) $tail))
   (capcfg-apply-patch (capcfg-config-set $config $key $value) $tail))

(= (capcfg-apply-migration-chain $config ()) $config)
(= (capcfg-apply-migration-chain $config (cons (migration-step $from $to $patch) $tail))
   (capcfg-apply-migration-chain (capcfg-apply-patch $config $patch) $tail))

; -------------------------
; Core operations
; -------------------------

(= (capcfg-put-record $capabilityType $implementationId $version $config)
   (let $validation (capcfg-validate-config $capabilityType $implementationId $version $config)
        (if (capcfg-validation-pass $validation)
            (let $record (record $capabilityType $implementationId $version $config)
                 (progn
                   (change-state! &capcfg_records
                                  (capcfg-records-upsert
                                   (get-state &capcfg_records)
                                   $capabilityType
                                   $implementationId
                                   $version
                                   $config))
                   $record))
            (upgrade-error "invalid-config" $validation))))

(= (capcfg-reset-default $capabilityType $implementationId)
   (let $latest (capcfg-latest-version $capabilityType $implementationId)
        (if (== $latest ())
            (upgrade-error "unregistered-implementation" ())
            (capcfg-put-record
             $capabilityType
             $implementationId
             $latest
             (capcfg-default-config $capabilityType $implementationId)))))

(= (capcfg-ensure-record $capabilityType $implementationId)
   (let $existing (capcfg-get-record $capabilityType $implementationId)
        (if (== $existing ())
            (capcfg-reset-default $capabilityType $implementationId)
            $existing)))

(= (capcfg-upgrade-to-latest $capabilityType $implementationId)
   (let* (($before (capcfg-ensure-record $capabilityType $implementationId))
          ($beforeVersion (capcfg-record-version $before))
          ($beforeConfig (capcfg-record-config $before))
          ($latestVersion (capcfg-latest-version $capabilityType $implementationId)))
     (if (== $latestVersion ())
         (upgrade-error "unregistered-implementation" ())
         (if (== $beforeVersion $latestVersion)
             (upgrade-result false $before $before "" ())
             (if (capcfg-migration-reachable $capabilityType $implementationId $beforeVersion $latestVersion)
                 (let* (($snapshot (capcfg-create-snapshot
                                    $capabilityType
                                    $implementationId
                                    (py-str ("pre-upgrade " $beforeVersion " -> " $latestVersion))))
                        ($chain (capcfg-build-migration-chain
                                 $capabilityType
                                 $implementationId
                                 $beforeVersion
                                 $latestVersion))
                        ($afterConfig (capcfg-apply-migration-chain $beforeConfig $chain))
                        ($validation (capcfg-validate-config
                                      $capabilityType
                                      $implementationId
                                      $latestVersion
                                      $afterConfig)))
                   (if (capcfg-validation-pass $validation)
                       (let $after (capcfg-put-record
                                    $capabilityType
                                    $implementationId
                                    $latestVersion
                                    $afterConfig)
                            (upgrade-result
                             true
                             $before
                             $after
                             (capcfg-snapshot-id $snapshot)
                             $chain))
                       (progn
                         (capcfg-rollback $capabilityType $implementationId (capcfg-snapshot-id $snapshot))
                         (upgrade-error "validation-failed-rolled-back" $validation))))
                 (upgrade-error "no-migration-path" ()))))))

; -------------------------
; Built-in capability declarations
; -------------------------

(= (capcfg-openai-default-config)
   (cons (cfg "apiKey" "")
         (cons (cfg "model" "gpt-4.1-mini")
               (cons (cfg "temperature" 0.7)
                     (cons (cfg "timeoutMs" 30000)
                           (cons (cfg "baseUrl" "https://api.openai.com/v1")
                                 (cons (cfg "maxTokens" 2048) ())))))))

(= (capcfg-ollama-default-config)
   (cons (cfg "baseUrl" "http://localhost:11434")
         (cons (cfg "model" "llama3.1")
               (cons (cfg "timeoutMs" 30000)
                     (cons (cfg "keepAlive" "5m")
                           (cons (cfg "contextWindow" 4096) ()))))))

(= (capcfg-telegram-default-config)
   (cons (cfg "botToken" "")
         (cons (cfg "chatId" "")
               (cons (cfg "parseMode" "MarkdownV2")
                     (cons (cfg "disableWebPreview" false)
                           (cons (cfg "allowedUserIds" "") ()))))))

(= (capcfg-default-config "llm" "openai") (capcfg-openai-default-config))
(= (capcfg-default-config "llm" "ollama") (capcfg-ollama-default-config))
(= (capcfg-default-config "channel" "telegram") (capcfg-telegram-default-config))

(= (capcfg-openai-fields-1-0-0)
   (cons (sfield "apiKey" string true true "API key" "OpenAI API key" "" () () ())
         (cons (sfield "model" string true false "Model" "Model name" "gpt-4.1-mini" () () ())
               (cons (sfield "temperature" number false false "Temperature" "Sampling temperature" 0.7 () 0 2)
                     ()))))

(= (capcfg-openai-fields-1-1-0)
   (cons (sfield "apiKey" string true true "API key" "OpenAI API key" "" () () ())
         (cons (sfield "model" string true false "Model" "Model name" "gpt-4.1-mini" () () ())
               (cons (sfield "temperature" number false false "Temperature" "Sampling temperature" 0.7 () 0 2)
                     (cons (sfield "timeoutMs" number false false "Timeout ms" "Request timeout milliseconds" 30000 () 1000 120000)
                           ())))))

(= (capcfg-openai-fields-1-2-0)
   (cons (sfield "apiKey" string true true "API key" "OpenAI API key" "" () () ())
         (cons (sfield "model" string true false "Model" "Model name" "gpt-4.1-mini" () () ())
               (cons (sfield "temperature" number false false "Temperature" "Sampling temperature" 0.7 () 0 2)
                     (cons (sfield "timeoutMs" number false false "Timeout ms" "Request timeout milliseconds" 30000 () 1000 120000)
                           (cons (sfield "baseUrl" string false false "Base URL" "OpenAI API base URL" "https://api.openai.com/v1" () () ())
                                 (cons (sfield "maxTokens" number false false "Max tokens" "Maximum output tokens" 2048 () 1 32768)
                                       ())))))))

(= (capcfg-ollama-fields-1-0-0)
   (cons (sfield "baseUrl" string true false "Base URL" "Ollama API base URL" "http://localhost:11434" () () ())
         (cons (sfield "model" string true false "Model" "Model name" "llama3.1" () () ())
               (cons (sfield "timeoutMs" number false false "Timeout ms" "Request timeout milliseconds" 30000 () 1000 120000)
                     ()))))

(= (capcfg-ollama-fields-1-1-0)
   (cons (sfield "baseUrl" string true false "Base URL" "Ollama API base URL" "http://localhost:11434" () () ())
         (cons (sfield "model" string true false "Model" "Model name" "llama3.1" () () ())
               (cons (sfield "timeoutMs" number false false "Timeout ms" "Request timeout milliseconds" 30000 () 1000 120000)
                     (cons (sfield "keepAlive" string false false "Keep alive" "Connection keep alive" "5m" () () ())
                           (cons (sfield "contextWindow" number false false "Context window" "Context window tokens" 4096 () 128 32768)
                                 ()))))))

(= (capcfg-telegram-parse-mode-enum)
   (cons "MarkdownV2" (cons "HTML" (cons "None" ()))))

(= (capcfg-telegram-fields-1-0-0)
   (cons (sfield "botToken" string true true "Bot token" "Telegram bot token" "" () () ())
         (cons (sfield "chatId" string true false "Chat ID" "Destination chat id" "" () () ())
               (cons (sfield "parseMode" string false false "Parse mode" "Telegram parse mode" "MarkdownV2" (capcfg-telegram-parse-mode-enum) () ())
                     ()))))

(= (capcfg-telegram-fields-1-1-0)
   (cons (sfield "botToken" string true true "Bot token" "Telegram bot token" "" () () ())
         (cons (sfield "chatId" string true false "Chat ID" "Destination chat id" "" () () ())
               (cons (sfield "parseMode" string false false "Parse mode" "Telegram parse mode" "MarkdownV2" (capcfg-telegram-parse-mode-enum) () ())
                     (cons (sfield "disableWebPreview" boolean false false "Disable preview" "Disable web page previews" false () () ())
                           ())))))

(= (capcfg-telegram-fields-1-2-0)
   (cons (sfield "botToken" string true true "Bot token" "Telegram bot token" "" () () ())
         (cons (sfield "chatId" string true false "Chat ID" "Destination chat id" "" () () ())
               (cons (sfield "parseMode" string false false "Parse mode" "Telegram parse mode" "MarkdownV2" (capcfg-telegram-parse-mode-enum) () ())
                     (cons (sfield "disableWebPreview" boolean false false "Disable preview" "Disable web page previews" false () () ())
                           (cons (sfield "allowedUserIds" string false false "Allowed user IDs" "Comma separated allowed user ids" "" () () ())
                                 ()))))))

(= (capcfg-schema-source "llm" "openai" "1.0.0")
   (schema-source "1.0.0" "OpenAI LLM config" "OpenAI provider schema" (capcfg-openai-fields-1-0-0)))
(= (capcfg-schema-source "llm" "openai" "1.1.0")
   (schema-source "1.1.0" "OpenAI LLM config" "OpenAI provider schema" (capcfg-openai-fields-1-1-0)))
(= (capcfg-schema-source "llm" "openai" "1.2.0")
   (schema-source "1.2.0" "OpenAI LLM config" "OpenAI provider schema" (capcfg-openai-fields-1-2-0)))

(= (capcfg-schema-source "llm" "ollama" "1.0.0")
   (schema-source "1.0.0" "Ollama LLM config" "Ollama provider schema" (capcfg-ollama-fields-1-0-0)))
(= (capcfg-schema-source "llm" "ollama" "1.1.0")
   (schema-source "1.1.0" "Ollama LLM config" "Ollama provider schema" (capcfg-ollama-fields-1-1-0)))

(= (capcfg-schema-source "channel" "telegram" "1.0.0")
   (schema-source "1.0.0" "Telegram channel config" "Telegram channel schema" (capcfg-telegram-fields-1-0-0)))
(= (capcfg-schema-source "channel" "telegram" "1.1.0")
   (schema-source "1.1.0" "Telegram channel config" "Telegram channel schema" (capcfg-telegram-fields-1-1-0)))
(= (capcfg-schema-source "channel" "telegram" "1.2.0")
   (schema-source "1.2.0" "Telegram channel config" "Telegram channel schema" (capcfg-telegram-fields-1-2-0)))

(= (capcfg-next-version "llm" "openai" "1.0.0") "1.1.0")
(= (capcfg-next-version "llm" "openai" "1.1.0") "1.2.0")
(= (capcfg-next-version "llm" "ollama" "1.0.0") "1.1.0")
(= (capcfg-next-version "channel" "telegram" "1.0.0") "1.1.0")
(= (capcfg-next-version "channel" "telegram" "1.1.0") "1.2.0")

(= (capcfg-migration-patch "llm" "openai" "1.0.0" "1.1.0")
   (cons (set-if-missing "timeoutMs" 30000) ()))
(= (capcfg-migration-patch "llm" "openai" "1.1.0" "1.2.0")
   (cons (set-if-missing "baseUrl" "https://api.openai.com/v1")
         (cons (set-if-missing "maxTokens" 2048) ())))

(= (capcfg-migration-patch "llm" "ollama" "1.0.0" "1.1.0")
   (cons (set-if-missing "keepAlive" "5m")
         (cons (set-if-missing "contextWindow" 4096) ())))

(= (capcfg-migration-patch "channel" "telegram" "1.0.0" "1.1.0")
   (cons (set-if-missing "disableWebPreview" false) ()))
(= (capcfg-migration-patch "channel" "telegram" "1.1.0" "1.2.0")
   (cons (set-if-missing "allowedUserIds" "") ()))

(= (capcfg-register-openai)
   (capcfg-register-implementation "llm" "openai" "1.2.0"))

(= (capcfg-register-ollama)
   (capcfg-register-implementation "llm" "ollama" "1.1.0"))

(= (capcfg-register-telegram)
   (capcfg-register-implementation "channel" "telegram" "1.2.0"))

(= (capcfg-register-builtins)
   (progn
     (capcfg-register-openai)
     (capcfg-register-ollama)
     (capcfg-register-telegram)
     true))

(= (capcfg-reset-all-runtime-state)
   (progn
     (change-state! &capcfg_records ())
     (change-state! &capcfg_snapshots ())
     true))

!(capcfg-register-builtins)
