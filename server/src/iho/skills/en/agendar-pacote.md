# Schedule the daily package routine

The routine runs the `prepare-package` ritual on its own, with nobody in the chat: it reads the person's
sources and completes the package the InHouseOS server prepares on business days ({{company_timezone}}).
`/goodmorning` then collects only what changed. It runs in the person's own account, with their
connectors; nothing leaves the company. With the time {{package_time}} equal to "off", the server
prepares no package: do not offer it.

1. **Client.** You know which client you run in; if unsure, ask: Claude (app, web or mobile), Claude
   Code or ChatGPT.
2. **Time.** Suggest business days at {{package_time}}, right after the server prepares the package,
   and, if they want, another time early in the afternoon. Before the server's time the routine finds no
   package and stops without writing.
3. **The routine's text**, to create or paste, in the person's language:
   > Prepare my daily package: in the InHouseOS connector, call os_get_skill with name
   > "prepare-package" and follow the steps. Do not ask anyone anything.
4. **Create it**, only with their ok, after showing name, time and text:
   - **Claude** (paid plans). With a tool to schedule in this conversation, create it with that tool.
     Without one, they ask in the conversation itself ("every business day at {{package_time}}, " and
     the text); Claude shows name, time and instructions and they confirm with **Schedule**. The
     **Scheduled → New task** menu works too. On Team and Enterprise, the owner must have turned the
     feature on. The routine runs in the cloud and uses the account's connectors: this one, calendar,
     email and chat on, with no "always ask" on reads.
   - **Claude Code**. With a tool to schedule in this session, create it with that tool. Without one,
     in the CLI, `/schedule` (needs the claude.ai login), or in the app, Code tab → **Scheduled**. The
     cloud routine sees only the claude.ai account's connectors, not those from `claude mcp add`. The
     app's local one runs only with the app open and the computer awake.
   - **ChatGPT**. They ask in the conversation ("every business day at {{package_time}}, " and the
     text) and ChatGPT confirms; or **Scheduled → New task**. Each plan limits active routines (5 on
     Plus, 15 on Pro). The documentation does not promise the routine can use custom connectors like
     this one: if the first run cannot reach InHouseOS, say so and do not insist; the server's package
     goes on and `/goodmorning` collects the rest when it runs.
5. **Check.** Ask them to run it once now and read `## Sources` in today's package
   (`wiki/daily/AAAA-MM-DD-pacote.md`): one subsection per source, with the time or the failure. Empty:
   say what was missing (a connector off, an approval waiting).
6. **Declined.** "Not now": `os_tips(not_now="agendar-pacote")`, and do not offer it again.
