; LLM dispatch wrapper used by the main loop.
; Dispatches to the current default LLM implementation.
(= (callLLM $send)
   (let* (($model (LLM))
          ($max_tokens (maxOutputToken))
          ($effort (reasoningMode)))
     (dispatch_default llm.generate $send $model $max_tokens $effort)))
