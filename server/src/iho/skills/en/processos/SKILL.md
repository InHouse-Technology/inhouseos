---
name: processes
description: Compares what happens with what the Playbook's processes say. Reads the tracker's per-process report and the process pages, points out bottlenecks (a step over its deadline, items piling up on one person, too much chasing), deviations that repeat, processes no one uses and missing processes (recurring items with no process), and proposes a path for each: a draft process, a change to the page or a project. It only proposes; nothing is written without an ok.
when: the person asks to review the processes, find bottlenecks, see "where we get stuck", compare what we do with the Playbook, propose projects from the processes, or types /processes
aliases: bottlenecks, process-review
docs: brain.md, company.md, tracker.md, projetos.md, armadilhas.md
---

# /processes

Answer in the person's language. Read this skill's `docs` and those in `docs_to_fetch` (one by
one, `os_get_skill` with `doc`). This ritual reads and proposes: no page, action, suggestion or
project is written without the person's explicit ok, item by item.

## 1. Scope

`iho_whoami` says who is asking. The default window is 90 days; the person may ask for another
one or a single process. The report sees what the person sees in the tracker: themselves, a
leader's team, everyone for C-level and admins. State the scope (`scope`) in the first line of
the answer.

## 2. Numbers

`tracker_process_report(days, process)`. If `playbook_checked` is `false`, the server does not
read the Playbook's processes: say so and continue with the numbers only.

If no process has linked actions (`processes` empty), linking has not started yet: say so in
one line, go straight to the missing processes (step 4) and offer to link what is loose
(step 6).

## 3. Pages

For each process in the report with actions, read `wiki/processes/<slug>.md` from the Playbook
with `brain_read(brain="company")`: the **Steps** (the numbering is the `#step`), deadlines and
SLAs, the **owner** (`owner`), the **Rules** and the **Signs it is not being followed**. For
the processes in `playbook_without_actions`, the name and the owner are enough. Never invent a
deadline the page does not have: without one, compare with the other steps and say the page
sets no deadline.

## 4. Compare

Each finding carries the report's number and the passage of the page it contradicts. A sample
of fewer than 5 actions in a process or step is indicative: show it, but do not propose a
project on it.

- **Slow step**: a step's `median_days_to_close` over the page's deadline, or a high
  `overdue_now` against `open_now`.
- **Items concentrated on few people**: in `waiting_on`, few people (`people`) for many of the
  step's open items, or several with overdue ones (`with_overdue`). It is capacity or a single
  point of failure, not blame: the report names no one, and neither does the finding.
- **Too much chasing**: `chases_per_done` of 2 or more. The step moves only when chased; the
  page almost always leaves the step's trigger or owner unclear.
- **Giving up**: a relevant `gave_up` against `done`.
- **Repeated deviation**: `deviations` of 2 or more. The process says one thing and people do
  another: either the rule is wrong or no one knows it.
- **Unused process**: in `playbook_without_actions`. It may just be unlinked, or the process
  aged: do not conclude, ask its owner.
- **Missing process**: in `unlinked`, group each area's example titles by what they ask for
  (the same verb and object, the same counterpart). Three or more in the window is a process
  that exists in practice and no one wrote down. Name it by its subject, not by a person.

Pick the strongest findings, at most 5, by size of effect (overdue items and days over the
deadline first). The rest go in one line.

## 5. Propose a path

Even in drafts, cite actions in the format from `tracker.md` → Cited items include their title.
For each finding, one path, the smallest that solves it:

- **Change to the page** (a missing deadline, an unclear step, the step's owner, a rule): draft
  the change and show the diff. The process owner publishes it, through `/promote`. A new rule
  that comes from a decision follows `company.md` (the decision in the tracker first).
- **Missing process**: draft the page on the Playbook's template (`_templates/processo.md`, if
  it exists), with `status: rascunho`, the steps inferred from the examples (cite the actions)
  and the owner to be confirmed. Publishing only through `/promote`, with the ok of whoever will
  own it.
- **Project**: when solving it takes work beyond the page (a system, another area, people, a
  contract). Draft the kickoff for `/new-project`: the problem with the numbers and the cited
  actions, the Compass goals it affects, the solution as a hypothesis and the suggested owner (the
  process owner). Open it only with an ok, through `/new-project`.
- **Tell the owner**: if the person asking is not the process owner, offer an action for the
  owner (`tracker_create_action` with `process=<slug>` and the numbers in `context`).

Each path the person agrees to see becomes a suggestion:
`tracker_create_suggestion(kind=promote, rule="processos:<slug>")` for a page or a new process,
`kind=other` for a project, with `entity_type=action` and `entity_id` when there is an action.

## 6. Link what is loose

Offer, with an ok: among the open actions with no process (`tracker_list_actions(process=none)`),
those that are clearly a step of a process in use. Show the list
(`[OL-0123](url) "qualify supplier" → compras#2`) and,
with a yes, `tracker_update_action(action_id, process=...)` on each. At most 20 at a time; when
unsure, leave it loose.

## 7. Answer

**Processes — last <N> days, <scope>**

One line: how many actions linked to how many processes, how many with no process.

**Findings**: one block per finding, with the number, the page passage and the proposed path.

**Missing processes**: suggested name, area, how many actions, two or three example actions in the same format.

**Next step**: the choices, one per line, for the person to say which one they want now.

Never: a ranking of people, sensitive content, a deadline the page does not have, writing
without an ok.
