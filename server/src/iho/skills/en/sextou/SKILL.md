---
name: weekly
description: Close out the week. Review of old items and what was given up, briefs opened, what got done (closed items, decisions, meetings, project updates), meetings with notes but no page, session drafts to organize, what slipped past the brief in chat, what is still open and what comes next week; save it in wiki/weekly/ and review the short memory (wiki/memory.md).
when: the person types /weekly, or asks to close out the week ("close the week", "week summary")
aliases: close-the-week, weekly-review
docs: brain.md, company.md, tracker.md, compass.md, projetos.md, armadilhas.md
---

# /weekly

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

Close the week so Monday starts clean. Run only when requested; nothing is scheduled. It can
run on any day: the week is the current one, from Monday (`SEG`) to today; next week runs from
the following Monday to Friday. Respond in the person’s language. Read this skill’s `docs` and those in `docs_to_fetch` (one by one, `os_get_skill` with `doc`) and
the Compass (`compass.md`). Before editing a brain file: `armadilhas.md`.

Prepare as in `/goodmorning` (`brain_status`, `BRAIN.md`, login email). If
`wiki/weekly/AAAA-Www.md` already exists for this week (ISO week), update that page instead of
creating another, and say so in one line.

**Do not call `tracker_digest`**: it counts as opening the daily brief. Read the tracker with
`tracker_list_*` and `tracker_adoption`, as in `/wrap-up`.

The `lint`, `sweep` and `meeting` rituals mentioned below come from this server: fetch the
steps with `os_get_skill(name=...)` and follow only the part indicated.

## Collect (read-only)

1. **Daily brief**: `tracker_adoption(person=<eu>)`: from `week`, the days this week with
   the brief opened and without it, against the week's goal (`tracker.md` → Adoption). `bomdia` and
   `fechamento` lines in `wiki/log.md` this week, to say how many days were closed.
2. **What got done**:
   - `tracker_list_actions(requester=<eu>, status=all)` and
     `tracker_list_actions(waiting_on=<eu>, status=all)`: those closed this week (`closed_at`
     this week, without repeating one that shows up in both), with the evidence.
   - `tracker_list_decisions(decider=<eu>, status=all)`: decided this week.
   - `wiki/meetings/` dated this week: title and the main decision.
   - `wiki/log.md`: `promover`, `ingest`, `reuniao` and `sweep` lines this week.
   - **Project updates**: for active projects the person owns
     (`tracker_list_projects(status="active")`), the `update_status` and this week’s update
     (`tracker_list_project_updates(slug, since=SEG)`), following `projetos.md`.
3. **Review of old items**: `tracker_review()`: the snapshot (`snapshot`), the items to review
   (`to_review`: what they owe that is older than 30 days or expires within 14) and what was
   closed over the last 8 weeks (`weeks`, `total`). Leaders: also `tracker_review(scope="time")`, the
   aggregate of their tree; C-level and admins: `tracker_review(scope="empresa")`, the aggregate
   and by area. A permission error on those two: the person does not lead, and the team part
   is not shown.
4. **Still open**: `tracker_list_actions` with `requester` = me and with `waiting_on` = me
   (`status=open`), and `tracker_list_decisions(decider=<eu>, status=open)`. Separate what the
   person owes, what they wait for from others and what waits on a third party
   (`waiting_external`). What is already in `to_review` is not repeated here.
5. **Next week**:
   - next week’s calendar: accepted or organized meetings with another participant; the ones
     the person organizes that still have no `## Pré-leitura` in `wiki/meetings/`;
   - actions whose SLA runs out next week, third-party `review_at` dates and decision
     deadlines;
   - their projects with an update due next week.
6. **This week’s signals** (`compass.md` → Management signals), only those that apply to the
   person: a manager with no 1:1 with a report for 21 days
   (org chart in the Playbook’s `wiki/org.md` and the calendar), a recurring meeting with
   3 editions without a decision.
7. **Brain health**: the `lint` review (`os_get_skill(name="lint")`), read-only. If there is
   already a `lint` line in `wiki/log.md` this week, only what changed since. Pending session
   drafts do not go here: they are in step 9.
8. **Meetings with notes but no page**: since the previous Monday, using the **After, in a
   batch** criteria of `meeting` (`os_get_skill(name="meeting")`). Official notes source at
   {{company}}: {{meeting_notes}}. Read only at this step.
   Check each decision, dependency/blocker and action against the transcript before proposing
   or saving anything. Read the passage, later mentions and recap. Record the final state with
   its timestamp (decided, discussed only or superseded idea). Only verified, decided items
   enter the queue or tracker. Ask about any unstated link to an OL, project or person.
   If time or evidence is missing, say so and mark the page **unverified**.
9. **Session drafts**: what is left to organize in `raw/sessoes/`, following `brain.md` →
   Session drafts: what `/wrap-up` did not organize this week, from any date.
10. **Slipped past the brief**: since Monday (or since the last `sweep` line in `wiki/log.md`,
   if newer), the **Collect** step of `sweep`, chat only (channels in `## Fontes` of the
   person’s page, DMs and group DMs) and only for three things:
   - a question or request from the person that got no reply from whoever was asked;
   - a promise of theirs with a deadline or owner ("I’ll send it Thursday") with no sign it
     was done;
   - a request addressed to them, with or without a mention, that they did not answer.
   Drop what is already in the tracker, in `wiki/daily/` or in this week’s `wiki/weekly/`, and
   apply the person's ritual preferences (`brain_me`). Classify as `sweep` does.
11. **Company sections**: each item of `company_sections` from `os_get_skill`, in order, by the
    rule in `company.md` → Running a section, with the week as the window. Read-only.
12. **Short memory**: `wiki/memory.md`, the `## Fechamento` of each `wiki/daily/` of the week and
    `wiki/overview.md`, if it exists (`brain.md` → Short memory).
<!-- agents -->
13. **Personal agents**: only if `personal_agent_usage` is among your tools (Agents plan);
   without it, skip this step and the Personal agents section, and do not mention the plan.
   - `personal_agent_usage(days=30)`: the agents that are theirs (`owner` equal to their email;
     an admin gets everyone's), with `track_record` per write tool and `routine_last_run_at`.
   - `tracker_list_actions(waiting_on=<me>, personal_agent=true, status=all)`: in the actions
     with a note this week, the rejected proposals (with the `agent_approval` comment) and the
     `verify_failed` and `error` results (with what the note says).
   - **Agent candidates**: in the actions where they are `waiting_on`, from the last 30 days
     and without `personal_agent`, the same request 3 times or more: same verb and object, in
     the same system, solved with the same steps. Drop what a published agent already does
     (`personal_agent_list`) and a candidate they turned down in an earlier `wiki/weekly/`.
<!-- /agents -->

## Present

For each item drawn from a source, link to it inline or name the source (`brain.md` → Source links).
Title **"Weekly — week of DD/MM"**. Keep it short, with a link and quoted context for each
tracker item (`tracker.md` → Cited items include their title). In this order:

1. **Review of old items** (right after the title):
   - **Snapshot**, one line: "You have 23 open: 9 overdue, 6 older than 30 days, 3 expire in
     the next 2 weeks." Nothing open: "Nothing open with you."
   - **Batch review**: each item of `to_review`, one line, with its age and "expires in N days"
     when `expires_in` comes, and the three ways out: **already done** (close `done` with
     evidence), **still valid** (a new due date, which counts as movement) or **I give up**
     (Given up, with `reason` `desistencia` or `perdeu_sentido`, `tracker.md` → Given up). The
     person answers in a batch ("1 and 3 are done, 2 holds until the 30th, I give up on the
     rest"); an item with no answer stays as it is. Up to 10; past that, the 10 that expire
     first and "N more".
   - **Investigate first**: the first 5 items of the batch review go through the **Cleanup**
     investigation of `/bomdia` (the `context`, in one call with `include_context=true` for the
     5, the source and the `notes`, at most two source reads per item). The
     line carries the way out the source points to, with the link ("already done: PR merged on
     11/12"), and what the agent can do in this conversation becomes a lettered offer (`go
     ahead A`). The person still decides; the investigation only spares them from having to
     remember.
   - **Closings**, one line with the 8 weeks' numbers (`total`): "3 given up and 2 expired out
     of 21 closed", and the trend from `weeks` ("rising", "steady", "falling"). No closed item:
     the line is omitted. If given up and expired rise, say once, without a lecture, that they
     may be promising more than fits. There is no score or percentage.
   - Leaders: one line with the team aggregate (`scope="time"`): snapshot and closings, no names,
     no comparing people. C-level: the company's and one per area. Nobody else sees these numbers.
2. **Daily brief**: "opened 5 of 5, closed 3".
3. **Done this week**: up to 8 lines, heaviest first (higher-weight project in the direction,
   decision before task). Group the small stuff.
4. **Project updates**: one line per project the person owns: this week’s update status
   colour, or "no update" with the deadline. `due` or `late`: the ready draft (`projetos.md` →
   Build the update draft) for them to confirm and the agent to post right there.
5. **Still open**: first what the person owes (with age and who asked), then what they wait
   for, then third-party waits, without repeating what is in the Review. An item
   partly delivered: retitle it to what is left or split it (`tracker.md` → Partial delivery).
6. **Next week**: by day, the meetings that matter and what is due. A meeting the person
   organizes without a pre-read: offer `/meeting` beforehand (`tracker_create_suggestion`,
   `kind: pre_read`, `rule: pre-leitura`).
7. **Signals**: one line each, only if any.
8. **Brain health**: the lint findings, one per line, with the proposed fix. Nothing found:
   "brain in order" in one line.
9. **Meetings without a page**: the **After, in a batch** of `meeting`, right here: one short
   proposal per meeting and one approval for the batch. No notes: the meeting and who it
   depends on.
10. **Session drafts**: as in `/wrap-up`, one short proposal per line and one approval for the
    batch; the tracker only as a proposal, and a decision only discussed does not become a
    decision. Nothing pending: the section is omitted.
11. **Slipped past the brief**: the result of step 10 of **Collect**, in the `sweep` lists, each
   item with a link and the evidence ("no reply since 09-30"), and what goes to the tracker
   with a short title and `context`. One approval for the batch.
   Nothing slipped: one line.
<!-- agents -->
    Right after it, **Personal agents**: one line per agent of theirs, with its name and, over 30 days,
    proposals, approved, rejected, applied and failures (`verify_failed` plus `error`). Then
    only what needs attention:
    - **A rejection or failure becomes a fix**: for each rejection or failure this week, what
      the definition should say so it does not happen again (a limit, a check, a step), with
      the proposed text.
    - **More autonomy**: a tool with `suggest_autonomy`, in one line: "<agent>: <tool>
      approved and applied N times in a row, no failure". The track record is the agent's own
      report: propose checking a sample in the target system through `target_ref`. Every
      write still asks for the ok; this is a signal, and the decision is theirs.
    - **Routine stopped**: `routine_last_run_at` empty or older than the last working day. One
      line and the offer of the **The routine** step of `/new-agent`
      (`os_get_skill(name="new-agent")`).
    - **Agent candidates**: up to 2, one line each, with the request, who asks, how many times
      in 30 days and the actions cited in this format. Offer to create the agent with `/new-agent`, now or later.
    With no agent of theirs and no candidate, the section is left out.
<!-- /agents -->
12. **Three priorities for Monday**: your proposal, in the order of the `/goodmorning` queue
    (`compass.md` → Criteria), counting what came in through **Slipped past the brief**. Not
    a commitment until the person says so.
13. **Short memory**: the deep review of `wiki/memory.md`, more than the daily one. What went
    off the agenda this week goes (a stalled project, a closed item, someone they stopped
    talking to); what came back on 3 or more days of the wrap-ups and session drafts goes up (an
    item still open, a person, a preference they repeated or corrected). The short diff,
    following `brain.md` → Short memory: with `autosave` `true`, written and shown for the person
    to adjust; otherwise in the approval with the rest.
14. **To learn**: `os_features(purpose="week")`, up to 2 features they do not use yet and nobody
    told them about, news first. One per line: the title, what it does in half a line and the request
    to paste (`ask`), in quotes. No item, or `tips` `false` ("no tips"): the section is left out. "Not
    now" for an item: `os_tips(not_now=<id>)`. It does not go into the week's page.

**Company sections** (`company_sections`) go right after this outline's `after_title` section
(`topo`: right after the title, before the Review), with their `title` and the format of their
Present; an empty one is omitted. A section's Queue goes into the Three priorities. **Hidden
sections** (`hidden_sections`): one that applies today to the person is left out, with the collection that only serves it; the core (domain check, privacy, never
sending, approval before writing, the `wiki/log.md` line (written under `brain.md` → Automatic notes)) never hides. If
`company_skill_warnings` came (admins only), one line in Brain health: how many were left out
and the files.

## Write

- `wiki/weekly/AAAA-Www.md`: the summary above, with frontmatter (`title: "Weekly — week of
  DD/MM"`, `created`, `updated`, `tags: [weekly]`, `sources`, `visibility: private`). With `autosave`
  `true`, write it directly; otherwise with the ok (`brain.md` → Automatic notes).
- Tracker: only with approval, as in `/wrap-up` (close with evidence, suggestions and their
  outcomes, `tracker_post_project_update` for a confirmed update). No new action for Monday’s
  priorities.
- Review: with approval of the batch, each way out with `expect_title_contains`: already done,
  `tracker_close_action` with the evidence; still valid, `tracker_update_action` with the new
  `due_at`; I give up, `tracker_close_action(status=wontfix, reason=...)` (`perdeu_sentido`
  with a one-line evidence). An item proposed and not answered becomes
  `tracker_create_suggestion` with `kind: close` and `rule: revisao`.
- Company sections: each one's Write, under its title, on the week's page.
- Meetings: with approval, pages and tracker through the **After, in a batch** of `meeting`
  (a `reuniao ... (lote do sextou)` line in the log), before saving the week’s page.
- Session drafts: with approval, the **Session drafts** of `brain.md` (pages, `wiki/index.md`,
  approved tracker operations and the `sessoes` line in `wiki/log.md`), before saving the
  week’s page. The file in `raw/sessoes/` stays as it is.
- Slipped past the brief: with approval, the **Write** step of `sweep`. The line
  `## [AAAA-MM-DD] sweep | semanal (sextou) desde DATA: N items, N new loops, N closed,
  N decisions` in `wiki/log.md`, even with zero items, follows `brain.md` → Automatic notes
  like the week's page: it opens the next sweep’s window.
- Lint: only with approval, item by item or as a batch, and the line `## [AAAA-MM-DD] lint |
  N findings, N fixed` in `wiki/log.md`.
<!-- agents -->
- Personal agents: a definition fix only with approval. Reread it with `personal_agent_get`,
  show the whole definition with the change and save it with `personal_agent_save`. Fix,
  autonomy and candidate become `tracker_create_suggestion` with `kind=other` and `rule`
  `agente:ajuste`, `agente:autonomia` or `agente:novo`. A candidate they turned down is written
  on the week's page, so it does not come back.
<!-- /agents -->
- `wiki/memory.md`: the review's rewrite, with today's `updated`, after saving the week's
  page, under `brain.md` → Automatic notes (`autosave` `true`: directly, with the diff;
  otherwise with approval).
- `wiki/log.md` (`brain_append`), with the week's page and under the same rule: `## [AAAA-MM-DD] sextou | briefs N/5, N closed, N decided,
  N open; review N items (N done, N new due date, N given up); next week: <the most important>`.
- Folder on disk: the backup at the end of `brain.md`.
