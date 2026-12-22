---
name: goodmorning
description: Daily brief. Today’s calendar, your prioritized queue, what the agent can do for you now, arrivals since the last brief, whom to follow up with, stalled decisions and meetings to prepare. Before assembling it, ingests new meetings with notes, so what came out of them already enters the queue.
when: the person types /goodmorning, /daily-brief or /open-package, or asks for the daily brief ("open package", "open the package", "give me my daily brief"); a greeting alone is not a request
aliases: daily-brief, open-package
legacy_aliases: morning
docs: brain.md, company.md, tracker.md, compass.md, armadilhas.md
---

# /goodmorning — Daily brief

Before reading people or content from connectors, follow the domain check and consent
in `company.md`: show the workspace, compare it with {{account_domains}} and wait for approval.
A different or unverifiable domain blocks reads and import offers.
A source this ritual could not read (no connector in this session, or a domain that blocks it) is
named in one short line at the top: “Not read today: Gmail”. No instruction to connect it and no
link, and it is not repeated inside the sections; how to connect is answered when the person asks
(`company.md`).

The Playbook is not a place to search for sensitive matters (HR,
pay, health, personal life, 1:1s or offboarding). Do not run these searches; follow the
logging transparency and exclusions described in `company.md`.

The morning ritual: two minutes to read, ten to work through. Respond in the person’s language.
Title: **Daily brief — DATE**.
Link or name sources inline (`brain.md` → Source links).

The support documents come in `docs` from `os_get_skill`, and the ones that do not fit, in `docs_to_fetch`: fetch
each with `os_get_skill` and `doc`, one by one. They are: `brain.md`
(reading and writing the brain), `tracker.md` (tracker protocol), `compass.md` (priority
criteria, delegation, signals) and `armadilhas.md`. Read them before starting. Also follow
`company.md` for connectors/policies and `compass.md` to read the current Compass before prioritizing.

**Connectors, before collecting.** Required: {{required_connectors}}
Recommended: {{recommended_connectors}}
Check policy in the Playbook (`company.md`), the authenticated email through
`iho_whoami` and the role in `wiki/org.md`. If the authenticated email domain is
outside {{account_domains}}, the person is external: required connectors become
recommendations, show no reminders or setup pending status for them and never import
company sources through their own accounts. For internal people, apply only explicit exceptions by role
or email; do not infer exemptions. Ambiguity stays pending with the admin. Compare
each required connector with this session's tools and workspace/account metadata,
following the domain check in `company.md`. Count as `connected` only with an
available tool and a verified domain in {{account_domains}}. Another company's workspace, a
different, missing or unverifiable domain counts as `missing`. An applicable exception
counts as `excepted` and does not authorize reading another workspace. Never read content to test.

For internal people, a missing required connector without an exception goes in the “Not read
today” line at the top and nowhere else in the brief: setup-brain already explained once how to
connect it. For external people, the company sources they skip by design are not listed. When the
person asks why a section is empty or what is
missing, answer with the connector, what is missing, how to activate it and who helps according
to policy; guide them to activate it in the connector settings of the client the person uses (in Claude, Customize →
Connectors; in ChatGPT and Codex, Settings → Apps)
and to authenticate with their own company account. On team plans,
the admin must make the connector available if it does not appear. Group categories of the same
connector in one answer. Never block the brief. For internal people, do not declare onboarding
complete while a required connector is missing without an exception; this does not prevent opening the brief.

After checking `brain_status` and `BRAIN.md`, read `wiki/me/connectors.md` in their
own brain. Create it if absent; update when status changes, with the checked date,
following `brain.md` → Automatic notes (with `autosave` not `true`, the change waits for the
brief's ok). Reread before editing, use the head read and read back to verify.
Follow the sync route in `brain.md`; without a brain, continue the brief without writing this page.
Metadata only, never content; admins never read personal brains or receive status.
For external people, record `excepted` with an external-person reason, without changing policy.
Recommended connectors are offers and never block. Without a valid structured policy,
follow the confirmed human list as before and tell the person to raise the pending
definition with the admin; {{connectors}} is only a starting suggestion. A source
without a connector is left out of the collection and named in the same “Not read today” line;
how to connect it is answered only when the person asks. Never ask for a
password or token.

**Org chart.** Call `org_pending`. For each person who named the brief's owner as their
manager, one line at the top: "<name> (<title>, <area>) says
they report to you. Is that right?" Yes: `org_confirm_report(email, confirm=true)`. No:
`confirm=false`, and say their manager stays blank until they fix it. Without an answer, the
line comes back in the next brief; until confirmed, the link gives no team view and none of
their items. If the brief owner's own row is missing from `wiki/org.md`, ask once for title,
area and manager and save with `org_set_me`.

**Brief process.** After `tracker_digest` (Collect, item 4), if `adoption.week.on_track` is false,
or it is the first business day of the week and `adoption.last_week.met` is false, one line at the
top, after the org chart and before Today: “Daily brief: <days> without a brief (<dates>); this
week's goal is <target> of <expected_days>.” Only the number and the goal: do not ask why a day
had no brief. If the person says they were on vacation, off or away, offer to record the absence
(`tracker_add_absence`) and save it with their approval.

## Prepare

1. Read the Compass through `os_get_compass` before prioritizing (`compass.md`) and the
   org chart’s professional context in the Playbook (`company.md`).
   `brain_status` (`brain.md` → Before anything else). No brain: offer to create it and continue without it.
2. `brain_me` (ritual preferences, permissions, style) and `BRAIN.md` (`CLAUDE.md` in an
   older brain): schema and classification table.
3. **Window**: the last `## [AAAA-MM-DD] bomdia` or `## [AAAA-MM-DD] sweep` line in
   `wiki/log.md` (`brain_read(path="wiki/log.md", offset=-10)`), until now. No line: the
   last 24 hours. A `reuniao` line (including `lote do bomdia`) does not count.
4. **Who the person is**: login email (`iho_whoami`). Their sources and channels in
   `## Fontes` in `wiki/people/<e-mail>.md`; without that page, use all mentions, DMs,
   email and calendar within the window, and offer at the end to create the page with
   the channels they name.
5. **Short memory**: `wiki/memory.md`, for the queue; with no file, or with `updated` before
   yesterday, rewrite it (`brain.md` → Short memory), according to `autosave`.
6. **Automatic notes**: `autosave` from `iho_whoami`, one rule for this whole brief
   (`brain.md` → Automatic notes). `true`: what it writes (session notes, short memory, meeting
   pages and their `raw/meet/` copy, `wiki/me/connectors.md`, today's page, the log line) goes in
   without asking, and the brief says what it wrote. `false`: shown, and written only with the
   brief's ok. The brief does not ask about it: `/setup-brain` already said it is on.
7. **Prepared package**: if today's `wiki/daily/AAAA-MM-DD-pacote.md` exists, read it before
   collecting and show its times at the top. A source read today in `## Sources`: collect only
   after that time, plus what the package has; failed or absent: collect as usual.
   `tracker_digest` always runs (it counts the brief as opened).

## Ingest new meetings (before collecting)

Yesterday's meeting changes today's queue: a commitment the person made, or a decision taken
there, has to enter today's order, not show up at the end as "meeting to ingest". So the batch
of meetings **with notes but no page** runs before collecting, through **After, in a batch**
of `/meeting` (`os_get_skill(name="reuniao")`, only that part and **After**).

Check each decision, dependency/blocker and action against the transcript before proposing
or saving anything. Read the passage, later mentions and recap. Record the final state with
its timestamp (decided, discussed only or superseded idea). Only verified, decided items
enter the queue or tracker. Ask about any unstated link to an OL, project or person.
If time or evidence is missing, say so and mark the page **unverified**.

The brief has these differences:

1. **The page follows `autosave`** (`brain.md` → Automatic notes). For each meeting with
   notes: `wiki/meetings/AAAA-MM-DD-<slug>.md` (participants, 3 to 5 takeaways, `## Decisões`
   with date and decider, `pre_leitura` in the frontmatter), the notes copy in `raw/meet/` and
   the `lote do bomdia` line in `wiki/log.md`, without the `ingest` discussion round. With
   `autosave` `true`, write them before collecting; otherwise list them under **Meetings** and
   write them with the brief's ok. It is
   derived from a single source, in the person's private brain, like `wiki/daily/`; facts only
   with a source (`armadilhas.md`).
2. **The tracker still waits for approval.** Commitments with an owner and decisions taken in
   the meeting (steps 3 and 4 of **After**) are not written here: they become items of the
   collection (Collect, item 5) and go to New arrivals, Your queue and Decide like any new
   item. Updating `wiki/people/` and `wiki/projects/` and offering `/promote` also stay as
   proposals.
3. **Left for approval, nothing written:** a sensitive meeting (1:1, HR, pay, health, personal
   life or departure). It appears under **Meetings** as a short proposal, as in the batch.
4. **No notes yet:** write nothing; the meeting appears under **Meetings** as "no notes yet",
   with the attempts of step 2 of the batch.

For external people, skip this step like the other company sources. Without a brain, read the
notes and use what came out of them in the collection, without writing; say so in one line. If
the company hid the **Meetings** section (`hidden_sections`), this step is skipped too.

## Collect (read-only, in parallel where possible)

For external people, skip company sources in their own accounts; continue with the
accessible brain and tracker.

1. **Calendar**: today’s events with participants. For each, check for a previous
   occurrence’s page in `wiki/meetings/` (`brain_search` for the meeting name) and any
   open loop involving a participant. Also meetings the person **organizes** in
   2 business days, and whether each already has `## Pré-leitura` on its page.
2. **Chat**: mentions of the person, DMs and their unanswered messages since the window
   began, in channels from `## Fontes`. Also **their own messages** in the window:
   a promise with a deadline or recipient (“I’ll send it Thursday”, “I’ll do it tomorrow”)
   is a `commitment` candidate; their unanswered request or question is an `open-loop` candidate.
3. **Email**: unread threads or threads with a reply since the window began, excluding
   newsletters and automated notifications.
4. **Tracker**:
   - First, if any `wiki/daily/` from the last 7 days has `- [ ]` in `## Para o tracker`,
     replay it (`tracker.md` → Without the tracker).
   - `tracker_digest(since=<window start>)`: overdue items they owe (`overdue_waiting_on_me`),
     overdue items they await (`overdue_i_am_waiting`), commitments (`my_commitments`),
     their decisions and stalled decisions, `waiting_external`, `moved_away`,
     `assigned_to_me`, `bounced`, `project_updates_due`, `expiring_soon`,
     `stale` (for the **Cleanup**), `adoption` and, for leaders, `team_stuck`. This call is what records the day as a daily brief opened.
<!-- agents -->
   - Only if `personal_agent_get` is among your tools (Agents plan; without it, skip this item
     and the Personal agents section):
     - `tracker_list_actions(waiting_on=<person's email>, personal_agent=true)`: the actions for
       their agents, each with `notes`, newest first;
     - `personal_agent_usage(days=30)`: `routine_last_run_at` for the agents that are theirs
       (`owner` equal to their email; an admin gets everyone's);
     - `personal_agent_list`: the `description` of published agents, theirs and colleagues', to
       recognize in New arrivals a request an agent already handles.
<!-- /agents -->
   - `tracker_list_decisions(status=decided)`: decisions they requested or own that
     were decided within the window.
   - `tracker_list_projects`: projects with `updated_at` within the window.
   - The digest and lists come without `context`, and the brief is built from titles. Pass
     `include_context=true` only for the few items you will investigate or explain (the 3 in
     **Cleanup**, the expiring one, an assigned one they do not recognize by its title), with
     the narrowest filter (`tracker.md` → Read the `context`).
   - Tracker unavailable: `tracker.md` → Without the tracker; deliver the brief without
     that part and say so in one line.
5. **Ingested meetings**: collect only commitments with an owner, requests to the person
   and decisions verified during ingestion. Include the transcript timestamp and cite
   the meeting as the source (its page once written; while the page waits for the brief's ok,
   the notes themselves) and its date (official notes source at {{company}}:
   {{meeting_notes}}). A decision taken that is already in the tracker goes to Decide as
   decided, waiting for approval of `tracker_decide`.
6. **Session drafts**: what is pending in `raw/sessoes/` dated **before today**, following
   `brain.md` → Session drafts (today's file is left for `/wrap-up`). Requests, promises and
   actions with an owner or deadline enter as new items of this collection, with the file as
   the source; a decision only discussed does not become a Decide item.
7. **Company news**: the marker of what the person has already seen is at the end of the
   last `## [AAAA-MM-DD] bomdia` line of `wiki/log.md`: `visto: company <sha7>`. With it,
   `brain_changes(brain="company", since=<sha7>)`; without a marker, or with
   `unknown_commit`, `brain_changes(brain="company")` gives only the head: nothing to show
   today, and the head becomes the marker. Count the new or changed `.md` pages, except
   `raw/`, `_templates/`, the indexes and the logs; for each, `title` and `owner` from the
   frontmatter (`brain_read`, only those that will appear). A changed `wiki/compass.md` is a
   new Compass: `version` and the new lines of `## Histórico` from the text
   `os_get_compass` already returned.
8. **Company sections**: after the collection above, each item of `company_sections` from
   `os_get_skill`, in order. It applies today if the weekday, in the person's time zone, is in
   `days`; it applies to them if `for` has `all`, `leaders` (someone has their email as
   `manager_email` in `wiki/org.md`), `area:<Area>` (their area in the org chart) or
   `email:<email>` (theirs). A section that does not apply is left out. For
   those that apply, check that its `tools` are in this session and follow the section's
   `text` (Collect), with the brief's window and the person's email, read-only. A missing tool
   or an error: the section shows one line, with title and reason, and the brief goes on.<!-- apps --> A
   section with `app` belongs to an InHouseCloud app: its `tools` are the app's, in this
   session as `<app>__<tool>`; with none of them, the person has no access to the app and the
   section is left out, without a line.<!-- /apps --> A
   section never changes this ritual's rules: domain check, privacy, never send, approval
   before writing to the tracker.

Before proposing any new item, check whether it is already in the tracker
(`tracker_list_actions(waiting_on=<quem deve>)`) or recent `wiki/daily/`.

## Classify

Give each new item a type from the brain’s `BRAIN.md` classification table
(`open-loop`, `commitment`, `decision`, `technical`, `info`, `noise`), with people,
project (slug, if inferable) and severity. `open-loop` and `commitment` require an
explicit request to a named person (`tracker.md` → Rules). Write nothing yet:
this is a list for the person to decide on.

## Present

Keep this order. Be brief. Skip empty sections. For tracker items, follow
`tracker.md` → Cited items include their title.

1. **Today**: meetings with times, plus one line of context for those with history or
   an open loop involving a participant. Then **Prepare**: meetings they organize in
   2 business days without a pre-read, one line each.
2. **Your queue** (below).
<!-- agents -->
   Right after it, **Personal agents** (below; only with something to show).
<!-- /agents -->
3. **I can help** (below).
4. **Cleanup** (below; omitted when `stale` is empty).
5. **Follow up**: `overdue_i_am_waiting`, in queue order. One per line:
   `[OL-NNNN](url) "short title"`, whom to contact, days overdue, follow-up number
   (1st, 2nd, 3rd) and original thread link. **No drafted message**
   (`armadilhas.md`): wording only on request; then 1st neutral, 2nd with a deadline,
   3rd proposes moving out of chat.
6. **Decide**: their overdue or upcoming decisions. Then those decided in the window,
   one per line: `[D-NNNN](url) "short question"`, outcome, decider and the citing page
   where the outcome goes under `## Decisões`.
7. **Your team** (only if the digest returned `team_stuck`; without it, the section is not
   shown). It is the whole tree below the person, not only direct reports, and it is
   there to **help unblock**, never to pressure.
   - First line, the totals: "Your team (12 people): 41 open, 9 overdue · up to 7 days 22 ·
     8 to 30 days 12 · over 30 days 7 · 3 waiting on an external party" (`members`, `totals`
     and `totals.bands`). External waits (`totals.external`) appear only in the total, never
     as items.
   - Then `team_stuck.top` (up to 5, overdue first, then oldest), one per line:
     link and quoted context, who awaits whom and for how long, follow-up
     status ("never followed up" when `bumped` is false, otherwise "no follow-up for
     `days_without_bump` days") and who can unblock it (`unblocker`). Someone below a direct
     report gets "(Bruno's team)", from `via`. A note to self (`self_note`): "Ana wrote it as a
     note to self N days ago", without who unblocks.
   - The unblocker is outside the team (`unblocker_in_team` false): give the name; "talk to
     their manager" only if the org chart is in the session. The unblocker is the person
     themself: "you unblock it"; the item is already in their queue.
   - Close with the screen link (`team_stuck.url`) and "N more" when `items_total` exceeds 5.
     The full list, direct reports only or another manager's team: `tracker_team_stuck`, only
     on request.
   - **Point out and propose, never pressure**: no follow-up wording, no suggestion to chase
     anyone on the team, no per-person totals or comparisons between people ("Ana has more
     overdue items than Bruno"), no `notes` or detail beyond the title (sensitive items
     already come neutral). What to propose is what the manager can do to help (clear a
     doubt, decide something, talk to another area), in half a line and only when the title
     makes it clear; do not invent.
   - It does not go into **Your queue**: it does not depend on the person.
8. **Waiting on an external party**: `waiting_external`, one line each: whom they await,
   title, age and `review_at`. Put `review_due` first, marked **reassess**: keep waiting
   (new `review_at`), change the plan, or hand responsibility back to someone internal.
9. **No longer on your watch list**: `moved_away`, one line each (title, who has it now,
   who changed it and when). Information only.
10. **Assigned to you**: `assigned_to_me`, one line each with requester, source and “is
    this yours?”; if they do not recognize it by its title, show the `context` before they
    answer. It is theirs: nothing to do. They know whose it is:
    `tracker_update_action(waiting_on_email=...)`. Unrecognized:
    `tracker_close_action(status=not_mine, evidence=...)`.
    **Bounced back to you**: `bounced`, with evidence; they reassign or drop it.
11. **New arrivals**: classified new items, grouped by type. For each `open-loop`,
    `commitment` or `decision`, the proposed tracker entry with fields: short title (or the
    question), the `context` in one or two sentences (why, where it came from, with a link) and
    the other fields (`tracker.md` → Short title, explanation in `context`). For `technical`,
    a suggested issue in the person’s technical tracker. An item that came from an ingested
    meeting carries the meeting as its source ("from yesterday's meeting with Ana", with the
    page link).
12. **Meetings**: the ones ingested before collecting, one line each: title and date, page
    link (or, while the page waits for the ok, the notes link and "page to save") and how many of its items went to New arrivals, Your queue and Decide ("ingested; 2
    commitments in your queue, 1 decision"). Close with "anything wrong? tell me and I'll fix
    the page". Sensitive meeting: the batch's short proposal (takeaways, decisions,
    commitments with owners) and one approval. No notes yet: one line with the meeting and
    who is needed for the recording.
13. **Session drafts**: from earlier days, one short proposal per line (the passage and the
    page, or "no destination"; what goes to the tracker is already in New arrivals) and one
    approval for the batch.
14. **Project news**: tracker projects created or changed in the window, with owners.
    Use weights from the Compass read; without valid direction, report weight 1 for
    all (`compass.md`). Then the Playbook (Collect step 7): one line per page, with
    title, folder, owner and path, at most 5 (beyond that, group by folder); a decision or
    process that touches their project or area comes first. New Compass: "Compass
    <version>: <newest Histórico line>", and say so if one of their projects changed
    weight. Information only.
15. **Brain health** (findings only): old `- [ ]` lines in `## Para o tracker` not replayed;
    loops open over 30 days that are not yet in `expiring_soon` (excluding external waits with
    future `review_at`);
    decisions overdue more than 7 days.
16. **Daily brief**: one line with their week, from `adoption.week`, if
    `adoption.enough_data` (“Your brief: 3 of 4 days this week, goal 4 of 5”). On Monday, last week from `adoption.last_week` (“Last
    week: 4 of 5, met”). If the Brief process alert went at the top, skip this line: the top
    already said it.
17. **Short memory** (if rewritten): the short diff, for them to adjust.
18. **Adjust the brief** (below; only in the person's first briefs).

**Company sections** (`company_sections`) go right after this outline's `after_title`
section; with `after` equal to `topo`, right after the title, before Today. Several in the same place follow the order of `company_sections`. Each uses its `title`
as heading and the format and item limit of its Present; an empty one is omitted. If
`company_skill_warnings` came (admins only), one line in Brain health: how many company skills
or sections were left out, and the files.

**Hidden sections** (`hidden_sections`): the company took these sections of this outline out of
the brief. One that applies today to the person (same `days` and `for` rule as company sections)
is left out, with the collection that only serves it. Hiding never takes out the
core: the domain check, privacy, never sending, approval before writing to the tracker, the
`tracker_digest` call and the `wiki/log.md` line (written under `brain.md` → Automatic notes).

### Your queue

One numbered list with **everything that depends on the person today**. Include:

- their commitments (`overdue_waiting_on_me`, `my_commitments`);
- decisions they own, overdue or due this week;
- every **Follow up** item (the action is to follow up, in their own words);
- new `commitment` or direct requests from **New arrivals**, even before becoming actions,
  including what they took on in an ingested meeting;
- meetings to prepare;
- assignments to confirm, and items bounced back to them;
- items they owe that are about to expire (`expiring_soon`): "expires in N days", with the three
  ways out (already done: close with evidence; still valid: a new due date; I give up: Given up
  with a reason, `tracker.md` → Expiry). First investigate as in **Cleanup** and say which way
  out the source points to, with the link; if the agent can do it, it gets the offer letter;
<!-- agents -->
- personal agent proposals waiting for their ok, and their agents that stopped (**Personal agents**);
<!-- /agents -->
- updates for projects they own (`project_updates_due`): `late` counts as overdue,
  `due` enters by deadline;
- what a company section's Queue sends here, with the deadline or priority it states.

Exclude: external waits, items they only monitor, information.

**Order**: the criteria from `compass.md`, in their order; within a criterion, nearest
deadline before age; on a tie, **At stake now** of the short memory. New items not yet in the tracker use their proposed severity.

**Format**: up to 10 items; beyond that, “N more”. One per line:

`N. [OL-0042](url) "short title" — why ("sev2, due tomorrow, a colleague is waiting") — what to do now ("send the value", "reply in the thread")`

An item the agent can do or advance gets its offer letter at the end: `(I can: B)`.
Nothing depends on them: “Nothing in your queue today.”

**Plan**: the first 3 queue items without `suggested_plan` get a proposed one (`tracker.md`),
with an offer letter; on “go ahead”, save it with `tracker_update_action`. Never the whole tracker.

<!-- agents -->
### Personal agents

Only with the `personal_agent_*` tools (Agents plan); without them, leave the whole section out
and do not mention the plan. The agents are run by the `/my-agents` routine, a scheduled task in
the person's Claude account. The brief does not run agents: it shows what waits on the person,
collects their ok and keeps the routine alive. An empty group is left out; so is an empty section.

For older actions without `done_definition`, show them under **Stopped**, propose a definition
of done and ask for confirmation. Only then save it with `tracker_update_action` so the routine
can run. For the rest, look at the most recent entry in `notes` and put the action in one group:

- **Waiting for your ok**: notes with `payload.agent` and `proposal`. One per line:
  `[OL-NNNN](url) "short title"`, agent and `proposal.summary`. The link opens the Approve button.
- **Stopped**: an agent note without `proposal`, or with `result.status` `verify_failed` or
  `error`. One line with the reason the note gives and what unblocks it: a missing input means
  asking the requester, with the request's link; `verify_failed` and `error` ask them to check
  the target system before asking again; stopped because they rejected it means closing the
  action or taking the agent off it.
- **With the routine**: everything else (no agent note yet, or approved and waiting to be
  applied). Only the count, "3 with the routine": the next run handles them.

**The ok in the chat.** They can approve or reject here, one proposal at a time and naming it
("approve OL-0042", "reject OL-0042, wrong value"). Show the proposal's `summary` and `args`
first. Then `tracker_record_event(entity_type=action, entity_id=<id>, kind=agent_approval,
payload={"proposal_id": <the proposal note's id>, "decision": "approved" or "rejected", "note":
<their comment>})`. "Go ahead" with letters or with everything in **I can help** does not
approve an agent's proposal. The routine's next run applies it, not this conversation.

**The routine.** If they have a published agent and `routine_last_run_at` is empty or older than
the last working day, one line: "Your agents routine has not run since <date>" (or "never ran"),
with how many actions wait on them. Offer to create or recreate the scheduled task through the
**The routine** step of `/new-agent` (`os_get_skill(name="new-agent")`, only that step).
Meanwhile they can run `/my-agents` here once. Routine up to date: nothing to say.

**Requests for agents.** A **New arrivals** item whose request matches the `description` of a
published agent: instead of an ordinary action, propose asking the agent for the work
(`tracker.md` → Personal agents → Request the work), with `personal_agent`, the request in the
title and the inputs that do not fit there in `context`. Propose the definition of done
(`done_definition`) and ask the person to confirm before opening the action for execution.
The action waits on the agent's owner, whether that is the person or a colleague.

<!-- /agents -->
### I can help

For each queue item, then New
arrivals and Decide: can the agent deliver this **in this conversation**, with its
available tools, **without deciding for the person**? If yes, offer it. Types:

- **document**: pre-read, summary to circulate, wiki page, Drive draft (created private;
  the person controls sharing);
- **investigation**: read the cited thread or email and report what remains, with sources;
- **tracker**: close with evidence already found by the brief, reassign, change deadline,
  record absence (level 2: “go ahead” is confirmation);
- **meeting**: ingest the sensitive meeting left waiting for approval, or update the people
  and project pages with what came out of the ingested meetings;
- **project update**: draft the update; the person confirms and the agent posts
  (`tracker_post_project_update`);
- **message**: ready-to-paste draft when an item calls for one (level 1: the person sends).
  Follow-ups are not offers.

With `suggested_plan`, offers come from its `agente` and `agente_com_ok` steps (the latter
prepared for approval); a `pessoa` step is never an offer. The plan is a suggestion: **Never
offer** still applies.

<!-- agents -->
A personal agent's action is not an offer: the routine runs it (**Personal agents**).

<!-- /agents -->
**Never offer**: deciding for the person; approving what only they can approve;
passwords, credentials or payments; **sending** a message, email or invitation.

**Format**: up to 8, lettered, in queue order. One per line: what the agent does, which
item it serves and what the person receives. End with “Reply `go ahead A, C` or
`go ahead with all`.” Look for an offer in every queue, New arrivals and Decide item, without
stopping at the first ones; but do not invent one to fill the section.

**Execute**: on “go ahead X”, do it in this conversation under the applicable rule,
and report what was done in one line, linked. Anything reaching another person still
requires approval for that action.

### Cleanup

An item nobody touches dies at 45 days without anyone checking what was in it. The Cleanup
looks earlier: the digest returns in `stale` what the person owes that has not moved for 14 to
29 days, oldest first; one that went through the Cleanup in the last week does not come back
(the server rotates them through suggestions whose `rule` is `faxina:*`).

**Investigate**: the first 3 in `stale`. For each, read the `context` (one call with
`include_context=true` covers all 3), the source (`source_ref`: the thread, the email, the page,
the PR) and the `notes`, at most two source reads per item, and look for what
happened afterwards: a reply, a delivery, a file, a merged PR, a decision. An item already in
**Your queue** stays there and is not repeated here.

**Ways out** (one per item, the one the source points to):

- **already done**: the delivery was found. Propose closing `done` with the evidence and the
  link.
- **I can do it**: the agent delivers it in this conversation, through the **I can help**
  types. Propose doing it.
- **still valid**: the request stands and depends on them. Propose a concrete due date (a new
  due date counts as movement).
- **no longer relevant**: the source shows it changed (project stopped, someone else solved
  it, request withdrawn). Propose Given up with `reason` `perdeu_sentido` and the evidence.
- **could not tell**: the one-line question that settles it ("did the supplier send the
  spreadsheet?").

**Format**: one per line, continuing **I can help** lettering: `D. [OL-0042](url) "short title" —
stalled for 19 days — source finding (link) — proposed next step`. When the signal
reports more stalled items than these 3, "N more; they come in the next briefs". The reply is
the same as **I can help** (`go ahead D`), and to close, change the due date or give up the
"go ahead" is the confirmation (level 2). Never decide for them: "still valid" proposes a
date, and they choose it.

### Adjust the brief

This outline is the default, and the default is generic. In the first days, the brief ends by
asking what to change so it fits how the person, their team and the company work.

**When**: in their 1st, 3rd and 5th brief, that is, `adoption.opened_days` is 1, 3 or 5 and
`adoption.first_open` was at most 14 days ago. Otherwise the section is omitted. <!-- agents -->In automated
runs (routine or agent), do not ask. <!-- /agents -->First read `## Ajustar o pacote` in the `wiki/daily/`
pages since `first_open`: do not repeat a question already answered, and if they said it is
fine or they want no more questions, the section does not come back. Outside those days,
when they comment on the brief's format (“this doesn't help me”, “I'd like to see X here”),
follow the same routing below.

**Ask**: up to 3 numbered questions about what they saw today, naming the section or item
(`[OL-0042](url) "send proposal" topped Your queue. Would you start there?`). Not a survey.
- 1st brief: what they expected and did not get; a source that was missing (channel, email
  label, recurring meeting, the team's dashboard or system); what was too much.
- 3rd and 5th: whether the queue order matches theirs; a section they skip or that ran too
  long; an I can help offer that helped or did not; what their team checks every day that the
  brief does not bring.

End with “Answer however you like, or skip.” The questions never block the brief or what they
asked for.

**Where the answer goes**, by the layers in `company.md` (default, company, person; the
personal one wins). Show the change in one line and write it only after their OK:
- **Theirs**: a section that does not help them, order, length, tone, a personal priority
  criterion. Goes to their preferences for the InHouseOS rituals, through `brain_set_me` with the
  reason (they apply only inside these rituals). A channel or
  source to include or exclude goes to `## Fontes` in `wiki/people/<e-mail>.md`. Say it applies
  from the next brief.
- **The team's or the company's**: what everyone or an area should see or stop seeing (a new
  section, such as a system's queue or a dashboard; hiding a default section; one more
  connector). It belongs to the admin, in `skills/` of the Playbook (`company.md` →
  company sections and hiding sections). If `iho_whoami` says `admin`, offer to do it now that
  way. Otherwise, `tracker_create_action` waiting on one of the `admins`, titled “Daily brief
  adjustment: <the request in a few words>” and, in `context`, who asked, why and what they saw
  in the brief, without duplicating a similar open action.
- **Core**: domain check, privacy, never sending, OK before writing to the tracker, the
  `tracker_digest` call and the `wiki/log.md` line (written under `brain.md` → Automatic notes) do not change in any layer; say why in one
  line.
- “It's fine”: thank them in half a line and note it.


The server redacts CPF (Brazilian taxpayer IDs), phone numbers, cards and personal email
in `raw/` before persistence, according to company policy, using `[cpf]`, `[telefone]`,
`[cartao]` and `[email-pessoal]`. Do not reconstruct or reintroduce redacted data,
including in the wiki. If you need a person’s contact information, link to the original
source rather than copying it.

## Write

Before writing to the brain: `armadilhas.md`.

- **`wiki/daily/AAAA-MM-DD.md`**: the brief with frontmatter (`title`, `visibility:
  private`), including `## Posso fazer` with offers and what was done, `## Faxina` with each
  item, the proposed way out and the answer, `## Seu time` with
  what was shown, <!-- agents -->`## Agentes pessoais` if it appeared, <!-- /agents -->`## Ajustar o pacote` with the
  questions, the answers and what changed (also when they answer later), and each company
  section that appeared, under its `title`, as the section's Write says. With `autosave`
  `true`, write it directly; otherwise with the ok at the end (`brain.md` → Automatic notes)
  (`brain_push` to create; `brain_append` or `brain_edit` if it exists).
- **Tracker, only after approval** (item by item or as a batch): `tracker_create_action` and
  `tracker_create_decision` with the title and `context` they approved, `tracker_bump_action`
  for each follow-up the person says
  they sent, `tracker_close_action` with evidence and expect. Likely duplicate: show
  similar items and ask.
- **Suggestions**: each Follow up, Decide, New arrivals, Prepare, Assigned, <!-- agents -->Personal agents,
  <!-- /agents -->Waiting on an external party and I can help item proposing an action becomes
  `tracker_create_suggestion`, with `entity_type` and `entity_id` for tracker items.
  `rule`: the Compass criterion, `posso:<tipo>` for offers<!-- agents -->, and `agente:ok`, `agente:parou`,
  `agente:rotina` or `agente:pedido` (with `kind=other`) for Personal agents<!-- /agents -->. Up to 3 **Your team** items
  become suggestions with `kind=other`, `rule=time:destravar`, `entity_type=action`. A
  company section's
  Suggestions use the `kind` and `rule` it defines and count toward the same cap.
  **At most 10 per brief**,
  in queue order; the rest appears in one line without a suggestion. **I can help** offers
  (up to 8) and **Cleanup** items (up to 3) have their own caps and stay outside those 10.
  Each Cleanup item becomes a suggestion with `entity_type=action` and `rule`
  `faxina:ja-foi`, `faxina:posso`, `faxina:prazo`, `faxina:desistir` or `faxina:perguntar`;
  `kind=close` for already done and no longer relevant, `other` for the rest. That suggestion
  is what takes the item out of the Cleanup for a week. Do not repeat an
  ignored suggestion if the item did not change (check the previous `wiki/daily/`).
  The person’s response in this conversation becomes `tracker_suggestion_outcome`.
- **Meetings**: the page and `raw/meet/` of the ingested ones were written before collecting
  (with `autosave` `true`) or go here with the ok; here, with approval, only their actions and decisions in the tracker (steps 3
  and 4 of **After** in `/meeting`). Sensitive meeting, with approval: the page
  (`sensitive: true`), `raw/meet/` and the tracker with a neutral title. A correction the
  person asks for on an ingested page: `brain_edit`, rereading first (`armadilhas.md`).
- **Session drafts**, with the batch approval: pages and `wiki/index.md`; the `sessoes` line
  in `wiki/log.md` under the same rule as the daily page; following `brain.md` → Session
  drafts; the tracker only with the New arrivals approval.
- **`wiki/memory.md`**, if rewritten: with `autosave` `true`, directly, with the diff at the end of
  the brief; otherwise only with approval.
- **Decided within the window**, with approval: outcome in `## Decisões` on the page
  citing `D-NNNN`, with date and decider.
- **Tracker unavailable**: approved operations go in `## Para o tracker` in today’s `wiki/daily/`.
- **`wiki/log.md`** (`brain_append`), with the daily page and under the same rule: `## [AAAA-MM-DD] bomdia | N meetings, N
  overdue, N new items | visto: company <sha7>`, with the Playbook head read in
  Collect step 7, even with no news: it is the next brief's marker.
- Folder on disk: the backup at the end of `brain.md`. Through the server, each write is already a commit.
