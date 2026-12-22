---
name: prepare-package
description: Completes the daily package before the conversation. It runs on its own, in the person's own scheduled routine (before dawn and at the check-ins), with nobody in the chat. It reads every connector they have and writes into the package the server prepared what arrived in each source, with the time it was read or its failure.
when: the person's scheduled routine asks to prepare or complete the daily package, or the person types /prepare-package
aliases: complete-package
docs: company.md, brain.md, armadilhas.md, tracker.md
---

# /prepare-package — Complete the daily package

You run on your own, in the person's scheduled routine, with nobody in the chat. Ask nothing,
send nothing to anyone, do not write to the tracker, and nothing leaves the company: you read
their sources and write only to their brain. The InHouseOS server already prepared its part
(tracker, Compass, sessions); you complete it with what only their connectors know. The daily
brief reads the result when they open the package.

The support documents come in `docs` from `os_get_skill`, and the ones that did not fit, in
`docs_to_fetch`: fetch each with `os_get_skill` and `doc`. Follow the domain check in
`company.md` (here without asking: what cannot be checked is not read) and read `armadilhas.md`
before writing. Here the tracker is only read, by the server; `tracker.md` is for the daily brief.

1. **Who, and whether to write.** `iho_whoami`. With `autosave` `false`, stop without writing
   anything: their package stays on the server, outside the brain, and the daily brief collects
   on the spot.
2. **Today's package.** `brain_read(path="wiki/daily/AAAA-MM-DD-pacote.md")`, with today's
   date. Missing: the server has not prepared today's yet (weekend, holiday or before the hour);
   stop without creating another file. Keep the `head`.
3. **Each source's window**: since that source's last read time in `## Sources` of today's
   package; with no read today, since the latest `## [AAAA-MM-DD] bomdia` line of `wiki/log.md`
   (`brain_read(path="wiki/log.md", offset=-10)`); without one, the last 24 hours.
4. **Sources**: every connector in this session that carries the person's work, not only chat
   and email: calendar, files, a task tracker, a help desk, a CRM, a database or any other MCP.
   Before reading each, compare the workspace or account domain with {{account_domains}}; different or
   unverifiable, do not read it: it becomes a failure ("domain not verified"). Read only: never
   send, reply, mark as read or change anything in the source. This connector (InHouseOS) is not
   a source.
5. **What goes in**, up to 8 lines per source, most important first: a request or question to
   the person still unanswered; their promise with a deadline or recipient; a decision taken; a
   new or changed deadline; a meeting today or tomorrow, with who attends; an item that changed
   state (ticket, issue, deal, alert). Each line with the source's permalink, or its name when
   there is no link (`brain.md` → Source links). Nothing sensitive (HR, pay, health, personal life, 1:1s, offboarding): at
   most "1 sensitive item, see the source".
6. **Write**, only inside `## Sources`, one subsection per source, with the time in the format of
   the server's sections:
   - `### <Source> — read at HH:MM` and the lines; with nothing new, the same line and
     `_Nothing new._`;
   - `### <Source> — failed at HH:MM: <short reason>` when reading failed or was blocked. A
     failure never disappears silently: it stays until a good read replaces it.

   A source's subsection already there is replaced by the new one; the first time, the
   placeholder text of `## Sources` goes. Never touch the server's sections or the rest of the
   file. `brain_edit` with the `head` read; on a conflict, reread and try once more.
7. **End.** Do not open a session, read the map, note in `raw/sessoes/` or write to
   `wiki/log.md`: that belongs to the daily brief, with the person. End with one line: sources
   read, failures and how many items went in.
