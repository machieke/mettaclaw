!(import! &self (library lib_import))
!(git-import! "/PeTTa/repos/mettaclaw")
!(import! &self (library mettaclaw ./src/helper.py))
!(import! &self (library mettaclaw ./src/capability_config))

!(println! (CAPCFG_REGISTERED (capcfg-list-registered)))
!(println! (CAPCFG_SCHEMA_OPENAI_1_2_0 (capcfg-schema-runtime "llm" "openai" "1.2.0")))

!(println! (CAPCFG_RESET_OPENAI (capcfg-reset-default "llm" "openai")))

!(println! (CAPCFG_SET_OPENAI_1_0_0
  (capcfg-put-record
    "llm"
    "openai"
    "1.0.0"
    (cons (cfg "apiKey" "sk-test-key")
          (cons (cfg "model" "gpt-4.1-mini")
                (cons (cfg "temperature" 0.7) ()))))))

!(println! (CAPCFG_UPGRADE_OPENAI (capcfg-upgrade-to-latest "llm" "openai")))
!(println! (CAPCFG_RECORDS (capcfg-list-records)))
!(println! (CAPCFG_SNAPSHOTS (capcfg-list-snapshots)))
