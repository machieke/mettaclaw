(= (getShellSkill $trusted)
   (if (== $trusted 1)
       "- Execute shell command without apostrophe in string: (shell string)"
       "- Shell execution disabled for untrusted sender"))

(= (getEvmBalanceSkill $trusted)
   (if (== $trusted 1)
       "- Read allowlisted EVM token balance: (evm-balance tokenSymbol)"
       "- EVM trading skills disabled for untrusted sender"))

(= (getEvmQuoteSkill $trusted)
   (if (== $trusted 1)
       "- Quote allowlisted EVM swap: (evm-quote tokenIn tokenOut amountInWei)"
       ""))

(= (getEvmPrepareSkill $trusted)
   (if (== $trusted 1)
       "- Prepare allowlisted EVM swap intent: (evm-prepare-swap tokenIn tokenOut amountInWei maxSlippageBps)"
       ""))

(= (getEvmConfirmSkill $trusted)
   (if (== $trusted 1)
       "- Confirm prepared EVM swap intent: (evm-confirm-swap intentId)"
       ""))

(= (getSkills $trusted)
   (;INTERNAL:
    "- Remember a particular string such as skills and memories: (remember string)"
    "- Query long-term memory for skills and memories: (query string)"
    ;SHELL AND FILE I/O:
    (getShellSkill $trusted)
    "- Read file to string: (read-file filename)"
    "- Write string to file: (write-file filename string)"
    "- Append line to file: (append-file filename string)",
    ;COMMUNICATION CHANNELS:
    "- Send message to user: (send string)"
    "- Search the web: (search string)"
    ;EVM DEFI SKILL:
    (getEvmBalanceSkill $trusted)
    (getEvmQuoteSkill $trusted)
    (getEvmPrepareSkill $trusted)
    (getEvmConfirmSkill $trusted)))

(= (read-file $file)
   (progn (translatePredicate (exists_file $file))
          (translatePredicate (read_file_to_string $file $content ()))
          $content))

(= (write-file $file $str)
   (progn (translatePredicate (open $file write $Out))
          (translatePredicate (write $Out $str))
          (translatePredicate (close $Out))
          True))

(= (append-file $file $str)
   (progn (translatePredicate (exists_file $file))
          (translatePredicate (open $file append $Out))
          (translatePredicate (write $Out $str))
          (translatePredicate (nl $Out)),
          (translatePredicate (close $Out))
          True))

(= (evm-balance $token)
   (py-call (evmtrade.evm_balance $token)))

(= (evm-quote $tokenIn $tokenOut $amountInWei)
   (py-call (evmtrade.evm_quote $tokenIn $tokenOut $amountInWei)))

(= (evm-prepare-swap $tokenIn $tokenOut $amountInWei $maxSlippageBps)
   (py-call (evmtrade.evm_prepare_swap $tokenIn $tokenOut $amountInWei $maxSlippageBps)))

(= (evm-confirm-swap $intentId)
   (py-call (evmtrade.evm_confirm_swap $intentId)))

(= (executeCommand (shell $cmd) 0)
   BLOCKED_UNTRUSTED_SHELL)

(= (executeCommand (evm-balance $token) 0)
   BLOCKED_UNTRUSTED_EVM)

(= (executeCommand (evm-quote $tokenIn $tokenOut $amountInWei) 0)
   BLOCKED_UNTRUSTED_EVM)

(= (executeCommand (evm-prepare-swap $tokenIn $tokenOut $amountInWei $maxSlippageBps) 0)
   BLOCKED_UNTRUSTED_EVM)

(= (executeCommand (evm-confirm-swap $intentId) 0)
   BLOCKED_UNTRUSTED_EVM)

(= (executeCommand $s $trusted)
   (eval $s))

!(import_prolog_functions_from_file (library mettaclaw ./src/skills.pl) (shell first_char))
