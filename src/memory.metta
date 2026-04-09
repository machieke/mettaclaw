;Configured at runtime memory and history in amount of characters:
(= (maxFeedback) (empty))
(= (maxRecallItems) (empty))
(= (maxEpisodeRecallLines) (empty))
(= (maxHistory) (empty))

(= (initMemory)
   (progn (println! "Initializing memory")
          (configure maxFeedback 50000)
          (configure maxRecallItems 20)
          (configure maxEpisodeRecallLines 20)
          (configure maxHistory 30000)))

(= (getPrompt)
   (read-file (library mettaclaw ./memory/prompt.txt)))

(= (getHistory)
   (dispatch_default memory.getHistory (maxHistory)))

(= (addToHistory $lastmessage $response $sexpr $msgnew)
   (dispatch_default
    memory.addToHistory
    (string-safe $lastmessage)
    (string-safe $response)
    (string-safe (swrite $sexpr))
    $msgnew
    (get-state &error)))

(= (appendToHistory $addition)
   (dispatch_default memory.appendToHistory (swrite $addition)))

(= (remember $str)
   (let* (($text (string-safe $str))
          ($time (get_time_as_string)))
     (dispatch_default memory.remember $text $time)))

(= (query $str)
   (let* (($text (string-safe $str))
          ($k (maxRecallItems)))
     (dispatch_default memory.query $text $k)))

(= (episodes $time)
   (dispatch_default memory.episodes $time (maxEpisodeRecallLines)))
