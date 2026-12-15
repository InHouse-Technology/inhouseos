---
title: Projects (kickoff, cycle update, closing)
---

# Projects: kickoff, cycle update and closing

One protocol for `/new-project`, `/project-update`, `/close-project`, the daily brief, the
wrap-up and `/weekly`.

Principle: **chase the project owner, not the task.** The update is a snapshot of the project in
the cycle, not a task list. Technical tasks stay in the company’s technical tracker; actions
between people, in the tracker.

## Where each thing lives

| What | Where |
|---|---|
| The whole kickoff (goal, problem, solution, goals, expected results, people, risks, links) | tracker, the project’s `kickoff` field (markdown) |
| Closing (verdict on the problem, deliveries, measured results and re-measuring, legacy, pending items, lessons, links) | tracker, the project’s `closing` field (markdown) |
| Owner, members, priority, dates, update cadence and kickoff summary (`objective`, `primary_goal` and `goals`, the secondary goals, `expected_results`, `area`) | tracker (`tracker_create_project` / `tracker_update_project`) |
| Cycle updates (history) | tracker (`tracker_post_project_update`), append-only |
| Project meeting report | tracker (`tracker_project_report`) |
| The project’s decisions, and those valid only inside it | tracker, decisions with `project=<slug>` |
| Processes the project created or changed, and rules that hold after it | Playbook, `wiki/processes/` and `wiki/policies/`, in `/close-project` and `/promote` |
| The owner’s notes and personal context about the project | the person’s brain, `wiki/projects/<slug>.md` |

The `slug` is the same in the tracker and the person’s brain. Priority lives only in the
tracker, and only C-level or an admin changes it. `kickoff` and `closing` are written by
`tracker_create_project` and `tracker_update_project`, always with the whole text shown first
and the owner’s approval. The project has no Playbook page. Old projects may have one
(`kickoff_ref`, or `wiki/projects/<slug>.md` in the Playbook): it is a historical archive,
read-only; with an empty `kickoff`, it is the project’s kickoff (`company.md` → Decisions and
projects).

## Cadence

Every new project starts **weekly, Friday 18:00**, in the tracker’s time zone. At kickoff the
owner can change it: `update_frequency` (`weekly`, `biweekly`, `monthly`), `update_weekday`
(`seg`..`dom`), `update_time` (`HH:MM`). A project that needs no update:
`update_frequency: null`. A cadence change applies from then on: an old cycle does not become
late.

The tracker computes the cycle state at read time (`update_status.state` on the project,
`project_updates_due` in the owner’s digest). There is no per-cycle pending item, so **never
open a tracker action as an update reminder**:

| `state` | What it means | What the agent does |
|---|---|---|
| `ok` | the cycle’s update is done | nothing |
| `pending` | missing, but not time yet | nothing |
| `due` | missing, and we are in the reminder window (P1: 2 business days before the deadline, P2: 1, P3: on the day) | goes into the queue and becomes a draft offer |
| `late` | the deadline passed without an update | top of the queue, as an overdue item |
| `off` | no cadence, or a project that is not `active` | nothing |

Only the **owner** is chased. A member may post the update, but the reminder does not reach
them.

## Build the update draft

The update is not a form for the person to fill in. The agent builds the draft from what
happened since the last update, and the owner only confirms or adjusts.

1. **Baseline**: `tracker_list_project_updates(slug, limit=3)`. The last update’s `next_focus`
   is the yardstick: did it happen or not?
2. **What happened since the last update** (read-only):
   - `tracker_list_actions(project=<slug>, status=all)`: closed and open in the period, the
     overdue ones;
   - `tracker_list_decisions(project=<slug>, status=all)`: decided and stalled;
   - `wiki/meetings/` and `wiki/daily/` from the period that mention the project;
   - the project’s `kickoff` (if empty, the old Playbook page, read-only) and the project’s
     page in the person’s brain;
   - the technical tracker, if the project has one there (status and milestones, never the
     task list);
   - the project’s chat channel, if the kickoff lists one.
3. **Draft**, short, each fact with its source (`armadilhas.md`, facts only with a source):
   - **Status colour** (`farol`): `on_track`, `at_risk`, `blocked`, `done`. `blocked` if
     something stops the project and depends on a third party or leadership; `at_risk` if the
     expected end slipped, if the last update’s focus did not happen or if there is an overdue
     sev1 or sev2 action in the project; `done` only if the owner says it is over; otherwise
     `on_track`. When torn between two, propose the worse and say why.
   - **What materially changed** (`summary`): 2 to 4 lines. Delivery, number, decision.
   - **Help or decision from leadership** (`help_needed`): only what needs someone above.
     Empty if nothing.
   - **Focus until the next one** (`next_focus`): 1 or 2 lines.
   - **Expected end** (`target_end_at`): only if it changed.
4. **Show it and wait for approval.** No source for a field: ask instead of inventing. Show with
   it the line the ritual writes in the person’s brain, if any, so the same ok covers both.
5. **Post**: `tracker_post_project_update(slug, farol, summary, help_needed?, next_focus?,
   target_end_at?, source="agent")`; if the person wrote the text from scratch,
   `source="manual"`. To correct later, post another: history is not edited.
6. `farol: done`: do not post or change the status here. Offer `/close-project`, which posts
   the final update, saves the `closing` and ends the project in the tracker.
7. A help request with a clear owner (someone needs to decide or do something): also propose
   the action or decision in the tracker, with `project=<slug>`, following `tracker.md`: a
   short title, with what is blocking and the options in `context`.

**Effectiveness:** offering to build the update is `tracker_create_suggestion(kind="other",
rule="projeto:update", entity_type="project", entity_id=<id>)`. If posted, `followed`.

## Project meeting report

For whoever runs the project meeting, or any leader who wants the snapshot:
`tracker_project_report(max_priority?, since?)`. It returns each active project with its cycle
state, latest update, colour change (`farol_changed`, `previous_farol`), moved end date
(`end_moved`), the projects whose update is missing or late (`missing`, `late`) and those asking
for help (`help_needed`). Through the connector the report names no one: no owner, update author
or missed cycles.

Present in this order: (1) help requests and decisions for leadership; (2) red and yellow
colours, with what changed; (3) end dates that slipped; (4) the projects whose update
is missing or late; (5) the rest in one line each. Do not rewrite the updates: cite them and give
the project’s link (the project’s `url`, when it is a complete address). If the person asks,
draft the message to the project's owner, which they send.
