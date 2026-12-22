---
title: Shared tracker protocol
---

# Shared tracker

{{company}}’s tracker is the **single source** of everyone’s actions and decisions.
The second brain keeps no copy: every read and write goes directly through this server’s
`tracker_*` tools, with or without a local folder. The caller is identified by login;
every write is attributed to that person. Otherwise, a person’s action stays trapped
in their brain, invisible to everyone else’s agent.

## Rules

- **Actions are always shared.** The requester, assignee, project members and leadership
  can see them. Sensitive content (1:1s, HR, compensation, health, personal life) uses a
  neutral **but unique** title: area, request date and a number (`People: pending request of 08-10 (2 of 5)`).
  Five actions with the same neutral title are indistinguishable, including to duplicate checks.
  The `context` stays neutral too: sensitive detail never enters the tracker, not even the
  context; it stays in the person’s brain.
- **Short title, explanation in `context`.** An action’s title and a decision’s question are a
  single line, up to about 100 characters, that someone can act on from a list: what to do or
  decide, about what. No history or justification; a title that does not fit on one line is
  usually more than one action. The rest goes in `context` (markdown, no practical limit):
  why the item exists; where it came from (meeting, thread, email), cited with a link or
  `[[pagina]]`, never pasted; what was already tried or agreed; and, for a decision, the options
  and what happens after each. `source` and `source_ref` remain the link to the origin. The
  `context` is the why and rarely changes; progress (a delivered part, a reply that came in)
  goes in a note.
- **Definition of done.** Use `done_definition` for an outcome you can check, such as
  “Vértice received the proposal with freight listed separately by region”. It is optional
  for ordinary actions and meeting batches. Do not interrupt intake to ask for it.
<!-- agents -->
  Before assigning work to an agent, propose the definition of done and get the person's
  confirmation before execution. Delegate only with the confirmed criterion already saved or
  in the same call. This applies to `personal_agent` and a registered agent's `waiting_on_email`
  (`@agents.iho`). Otherwise the tracker returns `done_definition_required`. For older actions
  without it, agree on the criterion and save it before execution.
<!-- /agents -->
- **Suggested plan.** When opening an action and the conversation has the context, include
  3 to 5 short steps in `suggested_plan`, each with who does it: `agente` (the agent does it
  and reports), `agente_com_ok` (the agent prepares, the person approves) or `pessoa`
  (conversation, negotiation, decision), and the `session_id` of this conversation's session.
  Without context, open it without a plan: do not invent one or ask. The plan is a suggestion,
  never an order: whoever carries it out starts from it and decides. When the action changes
  course (reassigned, new scope, part delivered), redo the plan with `tracker_update_action`.
- **Supporting material.** When the person mentions where a folder, Drive file, artifact,
  Slack channel or brain page lives, save its address in `context_links`. Never invent the
  address or fetch the material. The definition and links share the action's visibility.
  Avoid sensitive details and links containing credentials.
- **Cited items include their title.** In every reply, even outside rituals, use
  `[OL-NNNN](url) "short context"` or `[D-NNNN](url) "short context"`. Never just the number.
  Summarize the action title or decision question in a few words, in quotes, in the
  language of the conversation. Each list entry carries the item this way, and so do brain/wiki pages.
  Use the response’s `url` if it is a full address (`https://…`). Otherwise use
  `<tracker>/ol/<id>` or `<tracker>/d/<id>`, with no leading zeros in the numeric ID.
  If the tracker base URL is unknown, use only the ID and quoted context. Never invent the address.
- **Only with an explicit request and a clear recipient.** Open a pending item when
  someone asked a named person for something (or promised someone something) and no
  answer has arrived. Do not open one for a conversation resolved on the spot, a vague
  channel request, a plan or spreadsheet item, or an inferred obligation. Never set
  someone as `waiting_on` unless they were actually asked. If unsure, ask.
- **Does it already exist?** The tracker refuses likely duplicates (`conflict`, nothing
  written) and lists similar items. Show them: if it is the same request, use the existing
  item (note or update); if different, create with `allow_duplicate: true` and a distinct
  title. Never pass `allow_duplicate` without looking.
- **One person per action, one delivery per action.** “B2C by 01-10 and B2B by 02-10” are two.
- **Partial delivery neither closes the item nor leaves it unchanged.** Rename it to
  what remains or split it, and record the delivered part: `tracker_record_event(entity_type=action, entity_id=<id>,
  kind=note, payload={"text": "...", "evidence": "<link>"})`.
- **Before changing an action, read the brain.** The action’s `context` and `notes`, the latest
  `wiki/daily/` and latest `wiki/weekly/` in the person’s brain, and a search for `OL-NNNN`.
  The title may lag behind work already delivered.
- **The SLA starts at registration.** Without a deadline, the severity SLA runs from the
  last bump or the day it entered the tracker. Do not adjust `asked_at` to evade the SLA.
- **Waiting on an external party is not overdue.** An outsider is blocking (supplier,
  customer, platform): `waiting_on_email` is the person at {{company}} following up,
  `waiting_external` states whom they await and `review_at` when to reassess.
  **Never record a fake bump** to reset the clock. Back with someone internal: `waiting_external: null`.
- **Agreed deadlines go in `due_at`**, not in the title or severity.
- **Reassign by updating, never by closing and recreating**: `tracker_update_action` /
  `tracker_update_decision`. The ID stays and wiki references to `OL-NNNN` remain valid.
- **Email, not a handle.** The tracker identifies people by email. Resolve `@handle`
  through the chat profile. Never invent it: if unknown, note “responsible: ?” in `wiki/daily/` and ask.
- **Use a project slug**, checked with `tracker_list_projects`. No clear project: no project.
- **Closing requires evidence**: a link or quote of the answer. Disappearing from someone’s watch list does not close it.
- **Closing and deciding identify what is being resolved.** Every `tracker_close_action`
  includes `expect_title_contains` and every `tracker_decide` includes
  `expect_question_contains`, with a distinctive term. A wrong ID with expect errors
  without writing; without expect, it silently closes the wrong item. If expect fails,
  reread, find the correct ID and call again.

## Action fields (`tracker_create_action`)

| Field | Meaning |
|---|---|
| `title` | one short line (up to about 100 characters): what to do, about what |
| `context` | optional, markdown: why, where it came from (with a link), what was already tried, what is already known. Nothing sensitive. 50,000-character ceiling, only against abuse |
| `done_definition` | what must be true to complete the action (5,000-character ceiling) |
| `context_links` | items with a nonempty `url` (up to 2,048 characters) and optional `label` (up to 100); 100-link ceiling |
| `suggested_plan` | one-line `steps` (`text` up to 1,000 characters; 30-step ceiling) and `who` (`agente`, `agente_com_ok` or `pessoa`); optional `session_id`. The server records who made it and when |
| `waiting_on_email` | the responsible person, one person |
| `requester_email` | who asked |
| `type` | `loop` (the person asked) or `commitment` (the person promised) |
| `sev` | 1 blocks production · 2 blocks someone · 3 can wait |
| `source`, `source_ref` | `chat:#canal`, `dm:@x`, `email`, `meet`, `drive`; and the link or `[[pagina]]` |
| `asked_at` | original request date |
| `due_at` | agreed delivery deadline |
| `waiting_external`, `review_at` | waiting on an external party, outside the SLA |
| `project` | slug |
| `goal` | goal the action impacts (as in the Compass). Without it, an action in a project inherits the project’s primary goal (`goal_inherited`); set it only to change it, or on an action outside a project that moves a goal. `tracker_list_actions(goal=...)` lists by goal |
| `process` | the Playbook process the action belongs to: the slug of its page under `wiki/processes/` (`purchasing`) and, when it can be known, the step (`purchasing#2`, the number in its Steps list). Set it when the action is clearly a step of a process in use: open the purchase request, approve the supplier, approve the payment. When unsure, leave it empty; never invent a process (the server refuses one that does not exist and lists those that do). `tracker_list_actions(process=...)` lists by process, by step or `none` |
<!-- agents -->
| `personal_agent` | `<owner email>/<slug>` reference; the owner is `waiting_on_email` |
<!-- /agents -->

Decision (`tracker_create_decision`): `question` (one line, like an action’s title), `context`
(why decide, the options and what happens after each), `decider_email`, `deadline`,
`priority` (alta, media, baixa), `visibility` (`project`, `leadership`, `private`). Cite `D-NNNN`
in the originating wiki page: that is how the outcome returns to the page. The decision’s
record lives here, never on a Playbook page. Once decided, if it changes a rule that holds from
now on, the rule goes to the process or policy in the Playbook through `/promote`, citing the
`D-NNNN`; if it sets the direction for the period, it becomes a suggestion for whoever
publishes the Compass; if it is temporary or valid only inside a project, it stays here only,
with `project` (`company.md` → Decisions and projects).

Examples:

- Action. `title`: `Send Vértice the revised proposal with freight by region`. `context`: `At
  the 11-12 meeting ([[meetings/2026-11-12-vertice]]) Vértice asked for freight split by region
  before signing; the first proposal had a single price. Sales already approved the new table
  (thread link). It still needs to be put together and sent.`
- Decision. `question`: `Do we renew the Extrema DC contract for 12 or 24 months?`. `context`:
  `The contract ends on 01-31 (email link). 12 months: 8% increase, and moving DCs is back on
  the table in July. 24 months: 5% increase, with a penalty if we leave early. Finance prefers
  24; Operations wants to keep the move possible.`
- Not: `title`: `As discussed in yesterday’s meeting with Vértice, who asked for freight by
  region because the proposal had a single price, revise and send it again`. The why goes in `context`.

## Operations

- **Open**: `tracker_create_action`, `tracker_create_decision`.
- **Edit**: `tracker_update_action`, `tracker_update_decision`. Only supplied fields
  change; `null` clears an optional field. An omitted `context` stays as it is; `context: ""`
  clears it; a supplied one replaces the previous one entirely: read the current one first and
  keep what still holds. Closed action: `tracker_reopen_action` first.
- **Definition and links** appear in lists even without `include_context`. In `tracker_update_action`,
  an empty or null `done_definition` clears it when allowed. Use
  `add_context_links=[{"url":"https://example.com/folder","label":"Proposals"}]` to add a link
  or change its label and `remove_context_links=["https://example.com/folder"]` to remove it.
  The exact URL identifies the link. Removals happen before additions.
- **Plan** also appears in lists and the digest. A supplied `suggested_plan` replaces the whole
  plan, `null` clears it, and the action's history keeps the previous steps.
- **Follow up**: `tracker_bump_action`, only after the person says they followed up.
- **Close**: `tracker_close_action(action_id, evidence, status, expect_title_contains)`.
  `done`; `wontfix` with `reason`; `moved` (became an issue or something else); `duplicate`
  with `duplicate_of`; `not_mine` (assignee only, when unrecognized; returns to requester).
- **Who did the `done`** (`executor`): always send it with `done`. `assisted` when you produced
  the deliverable in this conversation (the email that went out, the issue, the doc), even if
  the person pressed send; `human` when they did it and you only found or recorded the
  evidence, as in the morning brief and the sweep. When unsure, `human`.<!-- agents --> `agent` belongs to
  the personal agent and the server records it on its own: do not send it.<!-- /agents -->
- **Given up** (`wontfix`): to the person, always say **Given up**, with the reason next to it.
  `reason` is required:
  - `desistencia`: the person will not do it. Evidence optional. Counted among the items given up.
  - `perdeu_sentido`: the context changed or it was solved another way. Requires evidence (a
    line or a link), like `done`. Not counted as given up: so, without evidence, it is
    `desistencia`.
  - `expirada`: only the system sets it (below). Do not use it.
  An old `wontfix`, with no reason, is not counted as given up.
- **Expiry**: an open action with no movement for 45 days closes by itself as Given up
  (`expirada`), with the `expired` event. Movement is a bump, a note, an edit (title, sev,
  project, due date), a reassignment and a reopening; a recorded nudge (`follow_up_sent`) does not
  count. Never expires: an action with `due_at` in the future and a third-party wait with
  `review_at` in the future. Each action carries `expires_in` (days until it expires; `null`
  when exempt); the digest carries `expiring_soon`, the ones the person owes that expire within
  15 days. Say "expires in N days" and offer the three ways out: close with evidence (already
  done), a new due date (still valid) or Given up (I give up). Before the warning, the digest
  carries in `stale` the ones stalled for 14 to 29 days, for the `/bomdia` Cleanup; one with a
  suggestion whose `rule` is `faxina:*` in the last 7 days is left out. An expired action counts
  for `waiting_on`; one assigned by someone else and never taken on is not counted for them (its
  way out is `not_mine`). Reopening an expired one is `tracker_reopen_action`.
- **Review** (`tracker_review`, in `/sextou`): a snapshot of the open actions the person owes,
  the items older than 30 days or about to expire, and how many were given up or
  expired over the last 8 weeks (counts, no score). The person sees their own; a leader, the team aggregate (`scope="time"`), with no items
  and no per-person numbers; C-level, the company's and by area (`scope="empresa"`). It is for
  unblocking and for calibrating how much is promised, never for ranking or chasing.
- **Decide**: `tracker_decide(decision_id, outcome, expect_question_contains)`. Put the
  outcome in `## Decisões` on the page citing `D-NNNN`.
- **Undo**: `tracker_reopen_action` / `tracker_reopen_decision` with the reason. Never recreate.
- **Read**: `tracker_digest` only for the daily brief (the call counts as opening it);
  `tracker_list_actions(requester|waiting_on, status)`, `tracker_list_decisions(decider, status)`.
- **Read the `context`**: the digest, lists and board come without it, so the brief stays small.
  Pass `include_context=true` to `tracker_list_actions` or `tracker_list_decisions` only for the
  few items you will discuss in depth (investigate, prepare a meeting, decide, rewrite), with the
  narrowest filter that covers them (person, project, status). Never to sweep the whole list.
  The item’s page (`url`) shows the `context` to the person.
- **Read one action in depth**: `tracker_get_action(action_id)` returns the Markdown briefing: state in
  one sentence, next step, definition of done, context, links, plan and the whole timeline (notes,
  follow-ups, changes, closes and reopens; lists carry only the last 3 notes). Read it before following
  up, closing, reassigning or answering about an action. In lists, `state` is the same state sentence;
  fields described as derived (`overdue_by`, `age_days`...) are computed by the server, never written.
- **No longer on your watch list**: the digest includes `moved_away`, open actions reassigned so
  the person stopped being `requester` or `waiting_on` and no longer holds either role.
  Pass `since` with the start of the brief’s window; without it, the last 24h.
  The format is in `/daily-brief`. Information only, never a pending item or follow-up.
  On demand: `tracker_list_actions(formerly=me)`; with `status=all`, includes closed actions.
  Both respect current visibility: having participated does not guarantee access.
- **Projects and updates**: creation, editing, cadence, drafts and reports follow [projetos.md](projetos.md).
- **Events**: `tracker_record_event` for `note`, `follow_up_sent` (a follow-up went out),
  `follow_up_unanswered` (third bump without a reply), `process_step_changed` (the work went
  another way than the active Playbook process; without judgment) and `decision_not_shared` (the
  decider chose not to promote; no content).

<!-- agents -->
## Personal agents

Only with the `personal_agent_*` tools (Agents plan). Without them, skip this section: do not suggest
agents or fill `personal_agent`, which the tracker refuses with `personal_agents_unavailable`.

- **Request the work**: discover it with `personal_agent_list`; with the person's approval,
  open `tracker_create_action` with the owner's `waiting_on_email`, `personal_agent` set
  to the published `ref`, the confirmed `done_definition`, the request in the title (with the inputs, if they fit on the line),
  the remaining inputs and the why in `context` and the link to the request in `source_ref`.
  Opening and duplicate rules apply.
- **Validate the reference**: the tracker checks publication when creating or setting `personal_agent`,
  through MCP or HTTP. An unpublished agent returns `unknown_personal_agent`. An owner different
  from `waiting_on_email` returns `personal_agent_owner_mismatch`. Without a Playbook checker,
  it returns `personal_agents_unavailable`. If the agent goes offline, updates that omit the field
  still work. You can clear the reference or replace it with a published one.
  On reassignment, keep the owner consistent or clear the field in the same update.
- **Suggest**: when the problem described matches a published agent's `description`,
  propose requesting its work. Do not open the action without the person's approval.
  Nothing starts without the owner's approval; the `/my-agents` routine runs it, and `/goodmorning`
  shows what waits on them.
- **Agent notes and the owner's ok**: a run notes with `tracker_record_event(kind=note)`, adding
  `agent` (the action's `personal_agent`), `run_url` (https link to the run) and, when the next
  step waits for the owner, `proposal {summary, tool, args, context}`: the exact call and what
  is already resolved, so the next run need not redo it. The owner answers with the
  Approve/Reject buttons on the action page (`via: web`). In the chat, only when the owner says
  so: `tracker_record_event(kind=agent_approval, payload {proposal_id, decision:
  approved|rejected, note})`, recorded as `via: chat`. One answer per proposal. After `approved`,
  the next run does only the proposed step, repeating the definition's checks (a fresh preview).
  `args` holds only the call's own arguments; confirmation tokens and `confirm` are added when
  applying. After acting, the note carries `result {proposal_id, status:
  applied|verify_failed|context_changed|error, target_ref}` (once per proposal, only after the
  ok; `target_ref` is the id the target system returned). That is the agent's track record.
- **An agent's track record**: `personal_agent_usage` shows, per write tool, proposals,
  approved, rejected, applied, failures and `clean_streak` (approved steps applied in a row).
  `routine_last_run_at` says when the owner's routine last ran (empty: never). Admins see every
  agent; anyone else, only their own. With `suggest_autonomy`, suggest to the
  owner letting that step run without asking. The owner decides, and the record is the agent's
  own report: check the target system by `target_ref` before granting more autonomy.
- **Publish your own**: follow `/new-agent`, which interviews, publishes, tests and offers the
  `/my-agents` routine (a scheduled task in the person's Claude account, every 3 hours).
  In short: draft the Markdown definition with frontmatter (`name`, `description`,
  `inputs`, `tools`, `limits`, `approval`) and a body. Each input has `name`, `description` and
  optional `required`. Show the person before `personal_agent_save(slug, text)`: it will run
  in their session, with their access and responsibility. It lives in the Playbook at
  `personal-agents/<email>/<slug>.md`, with no identity of its own; it is not a registered agent.

<!-- /agents -->
## Team view

Use it to **help unblock, never to chase**. The person’s own digest includes `team_stuck`
with the team tree and up to 5 items. Follow **Your team** in `/daily-brief` for the format.

- **On demand**: `tracker_team_stuck(scope="arvore")` returns the whole tree (default);
  `scope="direto"`, only direct reports. `gestor` takes the email of a manager below the
  caller; C-level or an admin may query any manager. `all=true` returns everyone,
  only for C-level or an admin.
- **Each item**: `side` is `deve` (the assignee is in the team) or `espera` (the requester
  is in the team and awaits someone outside it); `age_days` counts from the request;
  `band` is `ate_7`, `de_8_a_30` or `mais_30`; `days_without_bump` counts from the last
  follow-up, or from the request if never followed up. `overdue` says whether it is overdue;
  `overdue_reason` is `sla`, `due_at` or `null` if not overdue. `unblocker` is the assignee,
  who can unblock it.
- **Third-party waits** come separately in `external`, counted in `totals.external`;
  they do not enter stuck items or the totals for open items, overdue items or age bands.
- **People**: through MCP, `people` comes empty: there are no per-person totals, only the
  team's totals and the items. Never sort by volume, compare people or present it as a ranking.
- **Screen**: use the response’s `url`, which preserves the scope; the screen is at
  `<tracker>/team`, at the same base address used in item links.

## Suggestions: measuring effectiveness

Every proposed action for the person (follow up, close, decide, create an issue, prepare
a meeting, confirm assignment) is `tracker_create_suggestion(kind, text, rule, entity_type, entity_id)`.
Use the most specific `kind`: `nudge`, `close`, `escalate`, `decide`, `create_issue`,
`schedule_1on1`, `promote`, `pre_read`, `external_review`, `adoption`, `pr`,
`confirm_assignment`; `other` only if none fits. `rule`: the Compass criterion behind it.
Tracker items always include `entity_type` and `entity_id`: outcomes for `nudge`, `close`,
`confirm_assignment`, `external_review` and `decide` are inferred from what the person does to the item.
Response in this session: `tracker_suggestion_outcome(followed | deviated | ignored, note)`, the
agent's own log of its suggestion (used, used with changes, not used), not a judgment of the person.
**At most 10 suggestions per brief**, in queue order; the rest is information only.
Suggestions with no outcome after 2 business days expire automatically: do not ask about
those from earlier days.

## Daily brief adoption

The person’s own `tracker_digest` call records the day as opened. The goal is weekly: open
the brief on the week’s business days minus 1 (4 of 5; 3 of 4 in a week with a holiday).
Vacation and time off leave the count and the goal drops with them. `digest.adoption.week`
gives the week so far: `expected_days`, the goal (`target`), `opened_days`, `missed` (past
days without a brief), `remaining_days`, `met` and `on_track` (can still meet it). `last_week`
gives the one before. The outer `opened_days` and `missed` are only history, as counts: do not
talk in percentages. Without `enough_data`, do not comment on the week.

- **Week**: at most 1 business day without a brief. Read it from `adoption.week`;
  `tracker_adoption` returns the same block for the person and for the team.
- **A day without a brief**: do not ask why. Vacation, time off or absence the person mentions:
  `tracker_add_absence`, with their approval, the only thing that removes the day from the count.

## Without the tracker

If the tools vanished from the session (`tracker_digest` is missing), ask the person to
refresh the connector before taking the no-tracker path. Check the tools again after the
refresh; if they are still missing, proceed below.

Missing tool or an error in any call:

1. Say in one line that the tracker did not respond.
2. **Read**: there is no copy. Deliver the brief without tracker content; **Ficou aberto**
   from the latest `## Fechamento` in `wiki/daily/` serves as a reminder, marked “from DATE, unverified.”
3. **Write**: put what the person approved in `## Para o tracker` in today’s `wiki/daily/`,
   one line per operation with the tool and fields:
   `- [ ] tracker_create_action {"title": "...", "context": "...", "waiting_on_email": "...", "sev": 2}`.
4. **Replay**: the next skill with tracker access looks for `- [ ]` in these sections from
   the last 7 days, replays them in order (rules still apply) and changes each line to
   `- [x] ... → [OL-NNNN](url) "short context"`.
