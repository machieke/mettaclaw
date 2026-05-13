(= (getSkills)
   (;INTERNAL:
    "- Remember a particular string such as skills and memories: remember string"
    "- Query long-term embedding memory for skills and memories with short phrases only: query string"
    "- Episodes searches history for episodes around a time stamp, time format is same as in TIME: episodes time_string"
    "- Pin a certain string as short-term working memory item to keep track of task state: pin string"
    ;SHELL AND FILE I/O:
    "- Execute shell command without apostrophe in string, it returns the command output to you: shell string"
    "- Read file to string: read-file filename"
    "- Write string to file: write-file filename string"
    "- Append line to file: append-file filename string",
    ;COMMUNICATION CHANNELS:
    "- Send message to user: send string"
    "- Search the web: search string"
    "- Search the web using the Tavily Search Agent: tavily-search string"
    "- Get technical analysis for a stock ticker using the Technical Analysis Agent: technical-analysis ticker"
    ;ARC-AGI-3 TOOLS:
    "- Initialize ARC-AGI-3 environment and capture first terminal render: arc-init game_id"
    "- Initialize ARC-AGI-3 with specific mode (normal, online, offline, competition): arc-init-mode game_id mode"
    "- List currently available ARC-AGI-3 actions: arc-actions"
    "- Execute ARC-AGI-3 action by id or name (example ACTION1 or 1): arc-step action"
    "- Execute ARC-AGI-3 complex action with coordinates: arc-step-at action x y"
    "- Reset ARC-AGI-3 environment and capture render: arc-reset"
    "- Capture terminal render from latest ARC-AGI-3 observation: arc-render"
    "- Return last raw ARC-AGI-3 terminal render including ANSI codes: arc-render-raw"
    "- Show current ARC-AGI-3 scorecard summary: arc-scorecard"
    "- Close ARC-AGI-3 session and scorecard: arc-close"
    ;CODE EXECUTION:
    "- Execute MeTTa expression: metta sexpression"
    "Example to invoke Non-Axiomatic Logic via MeTTa: "
    "metta (|- ((--> (× sam garfield) friend) (stv 1.0 0.9))"
    "          ((--> garfield animal) (stv 1.0 0.9)))"
    "metta (|- ((==> (--> (× $1 elephant) eat) (--> $1 ([] dangerous))) (stv 1.0 0.9))"
    "          ((--> (× tiger elephant) eat) (stv 1.0 0.9)))"
    "Also: note the $1 for independent variables, and for negated knowledge use (stv 0.0 0.9)"
    "Additionally |- also works for revision, to merge evidence even when the term of both premises is the same."
    "You can also use PLN:"
    "metta (|~ ((Implication (Inheritance $1 (IntSet Feathered))"
    "           (Inheritance $1 Bird)) (stv 1.0 0.9))"
    "          ((Inheritance Pingu (IntSet Feathered)) (stv 1.0 0.9)))"))


(= (read-file $file)
   (progn (translatePredicate (exists_file $file))
          (translatePredicate (read_file_to_string $file $content ()))
          $content))

(= (write-file $file $str)
   (progn (translatePredicate (open $file write $Out))
          (translatePredicate (write $Out $str))
          (translatePredicate (close $Out))
          WRITE-FILE-SUCCESS))

(= (append-file $file $str)
   (progn (translatePredicate (exists_file $file))
          (translatePredicate (open $file append $Out))
          (translatePredicate (write $Out $str))
          (translatePredicate (nl $Out)),
          (translatePredicate (close $Out))
          APPEND-FILE-SUCCESS))

(= (tavily-search $query)
   (py-call (agentverse.tavily_search $query)))

(= (technical-analysis $ticker)
   (py-call (agentverse.technical_analysis $ticker)))

(= (arc-init $gameid)
   (py-call (arc_tools.arc_init $gameid)))

(= (arc-init-mode $gameid $mode)
   (py-call (arc_tools.arc_init $gameid $mode)))

(= (arc-actions)
   (py-call (arc_tools.arc_actions)))

(= (arc-step $action)
   (py-call (arc_tools.arc_step $action)))

(= (arc-step-at $action $x $y)
   (py-call (arc_tools.arc_step_at $action $x $y)))

(= (arc-reset)
   (py-call (arc_tools.arc_reset)))

(= (arc-render)
   (py-call (arc_tools.arc_render)))

(= (arc-render-raw)
   (py-call (arc_tools.arc_last_render_raw)))

(= (arc-scorecard)
   (py-call (arc_tools.arc_scorecard)))

(= (arc-close)
   (py-call (arc_tools.arc_close)))

!(import_prolog_functions_from_file (library OmegaClaw-Core ./src/skills.pl) (shell first_char gc read_file_tail))

(= (metta $str)
   (let $code (sread $str)
        (repr (swrite (eval $code)))))

(= (pin $x)
   PIN-SUCCESS)
