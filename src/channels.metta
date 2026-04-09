;configured at runtime:
(= (IRC_channel) (empty))
(= (IRC_server) (empty))
(= (IRC_port) (empty))
(= (IRC_user) (empty))
(= (commchannel) (empty))
(= (MM_URL) (empty))
(= (MM_CHANNEL_ID) (empty))
(= (MM_BOT_TOKEN) (empty))

;Connect all the channels:
(= (initChannels)
   (progn (println! "Initializing channels")
          (configure commchannel
                     (py-call (runtime.dispatch_init_channels (getDefaultCapability "commchannel") (argv 2))))))

;Receive the latest user message considering all communication channels:
(= (receive)
   (py-call (runtime.dispatch_receive_and_filter (commchannel))))

;Send a message to all communication channels:
!(change-state! &lastsend "")
(= (send $msg)
   (if (!= $msg (get-state &lastsend))
       (progn (change-state! &lastsend $msg)
              (let $safemsg (string-replace $msg  "\n" "\\n")
                   (let $temp (cut) (py-call (runtime.dispatch_send_message (commchannel) $safemsg)))) _)))
