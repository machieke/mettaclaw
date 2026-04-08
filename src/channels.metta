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
          (configure commchannel (py-call (helper.get_env_text "METTACLAW_COMMCHANNEL" "irc")))
          (if (== (commchannel) irc)
              (progn (let $chan (argv 2) (configure IRC_channel $chan))
                     (configure IRC_server "irc.quakenet.org")
                     (configure IRC_port 6667)
                     (configure IRC_user (py-call (helper.get_env_text "IRC_USER" "maxbotnick")))
                     (py-call (irc.start_irc (IRC_channel) (IRC_server) (IRC_port) (IRC_user))))
              (progn (configure MM_URL "https://chat.singularitynet.io")
                     (configure MM_CHANNEL_ID "8fjrmabjx7gupy7e5kjznpt5qh")
                     (configure MM_BOT_TOKEN "")
                     (py-call (mattermost.start_mattermost (MM_URL) (MM_CHANNEL_ID) (MM_BOT_TOKEN)))))
          (py-call (helper.set_active_commchannel (commchannel)))
          (py-call (helper.announce_auth_notice (commchannel)))))

;Receive the latest user message considering all communication channels:
(= (receive)
   (py-call (helper.receive_and_filter (commchannel))))

;Send a message to all communication channels:
!(change-state! &lastsend "")
(= (send $msg)
   (if (!= $msg (get-state &lastsend))
       (progn (change-state! &lastsend $msg)
              (let $safemsg (string-replace $msg  "\n" "\\n")
                   (let $temp (cut) (py-call (helper.send_message $safemsg (commchannel)))))) _))

;Search the internet for some information:
(= (search $msg)
   (py-call (websearch.search $msg)))
