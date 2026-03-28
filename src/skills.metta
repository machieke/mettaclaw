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

(= (getGmxSkill $trusted)
   (if (== $trusted 1)
       "- Prepare GMX perp order intent: (gmx-prepare-order market side collateralSymbol collateralAmountWei leverageX maxSlippageBps)"
       ""))

(= (getGainsSkill $trusted)
   (if (== $trusted 1)
       "- Prepare Gains Network trade intent: (gains-prepare-trade pair side collateralSymbol collateralAmountWei leverageX maxSlippageBps)"
       ""))

(= (getDydxSkill $trusted)
   (if (== $trusted 1)
       "- Prepare dYdX order intent: (dydx-prepare-order market side size price maxSlippageBps)"
       ""))

(= (getHyperliquidSkill $trusted)
   (if (== $trusted 1)
       "- Prepare Hyperliquid perp order intent: (hyperliquid-prepare-order market side collateralSymbol collateralAmountWei leverageX maxSlippageBps)"
       ""))

(= (getAsterSkill $trusted)
   (if (== $trusted 1)
       "- Prepare Aster perp order intent: (aster-prepare-order market side collateralSymbol collateralAmountWei leverageX maxSlippageBps)"
       ""))

(= (getLighterSkill $trusted)
   (if (== $trusted 1)
       "- Prepare Lighter perp order intent: (lighter-prepare-order market side size price maxSlippageBps)"
       ""))

(= (getPerpConfirmSkill $trusted)
   (if (== $trusted 1)
       "- Confirm prepared perp intent: (perp-confirm-intent intentId)"
       ""))

(= (getAaveSupplySkill $trusted)
   (if (== $trusted 1)
       "- Prepare Aave supply intent: (aave-prepare-supply assetSymbol amountWei)"
       ""))

(= (getAaveBorrowSkill $trusted)
   (if (== $trusted 1)
       "- Prepare Aave borrow intent: (aave-prepare-borrow assetSymbol amountWei rateMode)"
       ""))

(= (getMorphoSupplySkill $trusted)
   (if (== $trusted 1)
       "- Prepare Morpho supply intent: (morpho-prepare-supply assetSymbol amountWei marketId)"
       ""))

(= (getMorphoBorrowSkill $trusted)
   (if (== $trusted 1)
       "- Prepare Morpho borrow intent: (morpho-prepare-borrow assetSymbol amountWei marketId maxRateBps)"
       ""))

(= (getLendingConfirmSkill $trusted)
   (if (== $trusted 1)
       "- Confirm prepared lending intent: (lending-confirm-intent intentId)"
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
    (getEvmConfirmSkill $trusted)
    (getGmxSkill $trusted)
    (getGainsSkill $trusted)
    (getDydxSkill $trusted)
    (getHyperliquidSkill $trusted)
    (getAsterSkill $trusted)
    (getLighterSkill $trusted)
    (getPerpConfirmSkill $trusted)
    (getAaveSupplySkill $trusted)
    (getAaveBorrowSkill $trusted)
    (getMorphoSupplySkill $trusted)
    (getMorphoBorrowSkill $trusted)
    (getLendingConfirmSkill $trusted)))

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

(= (gmx-prepare-order $market $side $collateralSymbol $collateralAmountWei $leverageX $maxSlippageBps)
   (py-call (evmtrade.gmx_prepare_order $market $side $collateralSymbol $collateralAmountWei $leverageX $maxSlippageBps)))

(= (gains-prepare-trade $pair $side $collateralSymbol $collateralAmountWei $leverageX $maxSlippageBps)
   (py-call (evmtrade.gains_prepare_trade $pair $side $collateralSymbol $collateralAmountWei $leverageX $maxSlippageBps)))

(= (dydx-prepare-order $market $side $size $price $maxSlippageBps)
   (py-call (evmtrade.dydx_prepare_order $market $side $size $price $maxSlippageBps)))

(= (hyperliquid-prepare-order $market $side $collateralSymbol $collateralAmountWei $leverageX $maxSlippageBps)
   (py-call (evmtrade.hyperliquid_prepare_order $market $side $collateralSymbol $collateralAmountWei $leverageX $maxSlippageBps)))

(= (aster-prepare-order $market $side $collateralSymbol $collateralAmountWei $leverageX $maxSlippageBps)
   (py-call (evmtrade.aster_prepare_order $market $side $collateralSymbol $collateralAmountWei $leverageX $maxSlippageBps)))

(= (lighter-prepare-order $market $side $size $price $maxSlippageBps)
   (py-call (evmtrade.lighter_prepare_order $market $side $size $price $maxSlippageBps)))

(= (perp-confirm-intent $intentId)
   (py-call (evmtrade.perp_confirm_intent $intentId)))

(= (aave-prepare-supply $assetSymbol $amountWei)
   (py-call (evmtrade.aave_prepare_supply $assetSymbol $amountWei)))

(= (aave-prepare-borrow $assetSymbol $amountWei $rateMode)
   (py-call (evmtrade.aave_prepare_borrow $assetSymbol $amountWei $rateMode)))

(= (morpho-prepare-supply $assetSymbol $amountWei $marketId)
   (py-call (evmtrade.morpho_prepare_supply $assetSymbol $amountWei $marketId)))

(= (morpho-prepare-borrow $assetSymbol $amountWei $marketId $maxRateBps)
   (py-call (evmtrade.morpho_prepare_borrow $assetSymbol $amountWei $marketId $maxRateBps)))

(= (lending-confirm-intent $intentId)
   (py-call (evmtrade.lending_confirm_intent $intentId)))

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

(= (executeCommand (gmx-prepare-order $market $side $collateralSymbol $collateralAmountWei $leverageX $maxSlippageBps) 0)
   BLOCKED_UNTRUSTED_EVM)

(= (executeCommand (gains-prepare-trade $pair $side $collateralSymbol $collateralAmountWei $leverageX $maxSlippageBps) 0)
   BLOCKED_UNTRUSTED_EVM)

(= (executeCommand (dydx-prepare-order $market $side $size $price $maxSlippageBps) 0)
   BLOCKED_UNTRUSTED_EVM)

(= (executeCommand (hyperliquid-prepare-order $market $side $collateralSymbol $collateralAmountWei $leverageX $maxSlippageBps) 0)
   BLOCKED_UNTRUSTED_EVM)

(= (executeCommand (aster-prepare-order $market $side $collateralSymbol $collateralAmountWei $leverageX $maxSlippageBps) 0)
   BLOCKED_UNTRUSTED_EVM)

(= (executeCommand (lighter-prepare-order $market $side $size $price $maxSlippageBps) 0)
   BLOCKED_UNTRUSTED_EVM)

(= (executeCommand (perp-confirm-intent $intentId) 0)
   BLOCKED_UNTRUSTED_EVM)

(= (executeCommand (aave-prepare-supply $assetSymbol $amountWei) 0)
   BLOCKED_UNTRUSTED_EVM)

(= (executeCommand (aave-prepare-borrow $assetSymbol $amountWei $rateMode) 0)
   BLOCKED_UNTRUSTED_EVM)

(= (executeCommand (morpho-prepare-supply $assetSymbol $amountWei $marketId) 0)
   BLOCKED_UNTRUSTED_EVM)

(= (executeCommand (morpho-prepare-borrow $assetSymbol $amountWei $marketId $maxRateBps) 0)
   BLOCKED_UNTRUSTED_EVM)

(= (executeCommand (lending-confirm-intent $intentId) 0)
   BLOCKED_UNTRUSTED_EVM)

(= (executeCommand $s $trusted)
   (eval $s))

!(import_prolog_functions_from_file (library mettaclaw ./src/skills.pl) (shell first_char))
