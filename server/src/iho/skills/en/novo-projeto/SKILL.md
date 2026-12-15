---
name: new-project
description: Kickoff of a new project (or of an existing one without a kickoff). Goal, problem, solution, goals, expected results, risks, dates and people; update cadence; the full kickoff on the tracker project and linking the topic’s open actions and decisions.
when: the person says "new project", "project kickoff", "open a project", or types /new-project
aliases: project-kickoff, open-project
docs: brain.md, company.md, tracker.md, compass.md, projetos.md, armadilhas.md
---

# /new-project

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

Respond in the person’s language. Read this skill’s `docs` and those in `docs_to_fetch` (one by one, `os_get_skill` with `doc`) (`projetos.md` says where each thing
lives) and the Compass (`compass.md`). The project lives in the tracker: the full kickoff goes
in the project’s `kickoff` field, and nothing is written to the Playbook. A process the project
creates goes up to the Playbook in `/close-project`.

**Old pages:** older Playbooks may have project pages in `wiki/projects/` (or in the folder the
Playbook’s `CLAUDE.md` declares for projects). They are a historical archive: read them for
context, never write to them (`company.md` → Decisions and projects).

## 1. Does it exist?

- `tracker_list_projects`: a similar slug or name.
  - It exists with `kickoff` filled in: say so, show the link and stop. Cadence, dates or the
    kickoff itself are corrected with `tracker_update_project` (the whole kickoff, shown before
    saving); if the person wants to link what is already under way, go to step 5.
  - It exists with an empty `kickoff` and an old project page in the Playbook (the one in
    `kickoff_ref`, or `wiki/projects/<slug>.md`): read the page
    (`brain_read(brain="company", path=...)`). The kickoff was done there; say so and offer to
    bring it into the `kickoff` field (the page’s text, adjusted to step 3’s format, with
    approval). The page stays as it is.
  - It exists with no kickoff at all: this is the kickoff of an existing project; continue and,
    in step 4, update it.

## 2. Kickoff

Build what you can from what the person brought (document, thread, meeting, conversation) and
the period’s direction (`os_get_compass`: the period’s goals). Ask **in a single message** for
what is missing, with your proposal already filled in for them to correct:

| Field | Rule |
|---|---|
| Name and `slug` | short slug, `a-z0-9-`, the same in the tracker and the person’s brain |
| Owner | one person (an email at {{domain}}); default: the caller |
| Members | emails; do not invent: if you do not know who someone is, ask |
| Responsible area | the area of {{company}} that runs the project (the Playbook’s `wiki/org.md`) |
| Goal | 1 or 2 lines: what changes when the project ends |
| Problem | what hurts today, with a number and source when available; why now |
| Proposed solution | the path, in a few lines, and what is **out of scope** |
| Goals affected | the period’s goals in the Compass: **one** official primary goal (the one the project moves most; the project’s actions inherit it) and the secondary ones, if any. An enabling project says which goal it unlocks |
| Expected results | at least one **indicator** with source, baseline, target and deadline: it is the yardstick for `/close-project`. The baseline comes from the data source the company uses, with the link to where it came from. Without an indicator the kickoff does not close: propose one and ask |
| Risks and dependencies | what could prevent the result and whom the project depends on; empty if nothing |
| Start and expected end | ISO dates |
| Update cadence | **weekly, Friday 18:00** by default; just confirm. Other: `biweekly`/`monthly`, day `seg`..`dom`, time `HH:MM`. No update: only if the person asks |
| Priority | only C-level or an admin sets it (the tracker refuses others). For everyone else the project starts with the default priority and leadership decides: say so in one line |
| Links | project in the technical tracker, chat channel, documents |

Facts only with a source: a number without a source becomes a question or stays `(inferido)`.
Nothing sensitive (pay, health, 1:1) goes into the kickoff: whoever sees the project in the
tracker reads the kickoff.

## 3. Show it and wait for approval

Show the whole kickoff, the tracker fields (owner, members, dates, cadence, priority) and the
private page `wiki/projects/<slug>.md` of step 6 as it will be written. Wait for approval: the
same ok creates the project in the tracker and writes that page.

The kickoff is markdown, in this order (if the Playbook has a kickoff process in
`wiki/processes/`, follow it too and say which):

```markdown
Kickoff on AAAA-MM-DD, with <emails of who took part>.

### Why it exists
<the goal>

### Problem
<what hurts today, with a number and source; why now>

### Proposed solution
<the path>
Out of scope: <what is not included>

### Goals affected
Primary: <goal>. Secondary: <goals>.

### Expected results
| Indicator | Baseline | Target | Deadline | Source |
|---|---|---|---|---|

### People
Owner: <email>. Members: <emails and role>. Area: <area>.

### Risks and dependencies
- <risk or dependency>

### Links
- <technical tracker, chat channel, documents>
```

## 4. Tracker

New project: `tracker_create_project(slug, name, owner_email, members, kickoff, objective,
primary_goal, goals, expected_results, area, started_at, target_end_at, update_frequency, update_weekday,
update_time, priority?)`. `kickoff` is step 3’s text, whole; `objective`, `primary_goal` (the
primary goal), `goals` (the secondary ones) and `expected_results` are the structured summary
the update, the report and the brief read. Do not pass `kickoff_ref`: it only exists as a link
on old projects. It already existed: `tracker_update_project` with the same fields (an old
`kickoff_ref` stays as it is). Read `update_status.due_at` in the response: it is the first
update deadline.

## 5. What is already under way

Right after step 4, before creating any new action or decision for the project. The update, the
report and `/close-project` only see what has `project=<slug>`, and kickoffs often arrive with
dozens of the topic’s actions already open, without a project, spread across areas.

1. **Candidates** (read-only): `tracker_list_actions(status=open)` and
   `tracker_list_decisions(status=open)`, filtered by you:
   - **topic**: 3 to 6 terms and synonyms from the kickoff’s name, problem and solution, in the
     action’s title and notes, in the decision’s question. The scan runs without `context`; pass
     `include_context=true` only to settle a few doubtful ones, with the narrowest filter
     (person, status);
   - **people**: owner and members in `requester`/`waiting_on` (action) or `decider`/`requester`
     (decision). A person alone is not enough: the topic has to match too.
   What already has `project=<slug>` stays out. The tracker returns only what the caller can
   see: say so in one line, because there may be more in other areas.
2. **Show the owner**, in two groups: **no project** and **in another project** (with that
   project’s name). Each line: ID and title, who waits on whom, for how many days and why it was
   included (term or person). Mark the clear links as proposed; doubtful ones go separately.
   More than 20: group by area or subtopic and ask for approval per group. None: one line.
3. **Link with approval**: `tracker_update_action(action_id, project=<slug>)` and
   `tracker_update_decision(decision_id, project=<slug>)`, only that field; never close and
   recreate.
   - **In another project**: it changes only with that project’s owner’s approval
     (`tracker_list_projects`). Draft the message for the person to send and save only when
     they say the other owner agreed.
   - **No permission**: do not insist. List at the end who can link it (who asked or who owes)
     and offer to draft the request.
4. Only then, if the kickoff asked for something that is not in the tracker, propose the new
   action or decision with `project=<slug>`, following `tracker.md`: a short title and, in
   `context`, the part of the kickoff that calls for it (cited, not pasted) and the why.

## 6. The person’s brain and wrap-up

- `wiki/projects/<slug>.md` (private): the project in the tracker (slug and link), the person’s
  role and their own notes and personal context, which do not go to the tracker. `sources`
  with the origin. Shown in step 3 with the kickoff and written with its ok: a page outside `autosave`, so it waits for the person's ok (`brain.md` → Automatic notes).
- `wiki/log.md`: `## [AAAA-MM-DD] novo-projeto | <slug>: kickoff in the tracker, update
  <frequency> until <day> <time>, N actions and N decisions linked`, under `brain.md` → Automatic notes (with `autosave` `true`, write it and say so; otherwise show it and write it on a yes).
- Answer in 3 lines: the project in the tracker (the `url`, if complete), the first update
  deadline and what was linked in step 5.
- Folder on disk: the backup at the end of `brain.md`.
