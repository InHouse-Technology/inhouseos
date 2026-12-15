---
name: close-project
description: Official closing of a project, the partner to /new-project. Verdict on the kickoff’s problem, deliveries against the solution, indicator results (and re-measuring what cannot be measured yet), the processes and rules that remain, where pending items go, materials; saves the closing on the tracker project, takes the processes it created to the Playbook and ends the project.
when: the person says "close the project", "end the project", "project closing", "the project is over", or types /close-project
aliases: end-project, project-closing
docs: brain.md, company.md, tracker.md, compass.md, projetos.md, armadilhas.md
---

# /close-project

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

Respond in the person’s language. Read this skill’s `docs` and those in `docs_to_fetch` (one by one, `os_get_skill` with `doc`). The closing goes in the tracker
project’s `closing` field (`projetos.md`), not in the Playbook. Only the processes the project
created or changed go up to the Playbook, through steps 2 to 4 of `/promote`
(`os_get_skill(name="promote")`), plus the rules that came out of the project’s decisions,
through `/promote`’s **Decision made**, with the decider’s consent. If the Playbook has a
project-closing process in `wiki/processes/`, follow it too and say which.

**Company layout:** the Playbook paths cited here are the default. If the Playbook
has a `CLAUDE.md` at its root, its folders, templates, index, log and page types prevail;
the rules on what may go up, consent and sensitive content still apply.
Old project pages (`wiki/projects/` or the folder the Playbook’s `CLAUDE.md` declares) are a
historical archive: read them, never write to them (`company.md` → Decisions and projects).

Principle: **the project existed to solve a problem, not to carry out the proposed solution.**
The closing first answers whether the problem was solved; deliveries come after, as evidence.
What the project left behind (processes, materials, indicators) must stay findable by anyone,
and by their agent, long after the end.

The **owner** of the project confirms. If the person running this is not the owner, build
everything and the final text goes to the owner to validate before saving; draft the message,
do not send it.

## 1. Which project and what already exists

- `tracker_list_projects`: find the slug (the person gave the name, or list the `active` ones
  they own and ask which). Read the whole project, with `kickoff` and `closing`.
  - `closing` filled in: the project has already been closed. Say so, show the link and stop.
    Correcting the closing is `tracker_update_project(slug, closing=<the whole text>)`, shown
    before saving.
  - A `done` project without `closing`: a retroactive closing; continue. In step 9 the status
    is already `done`.
  - Empty `kickoff`: look for the project’s old page in the Playbook (the one in `kickoff_ref`,
    or `brain_read(brain="company", path="wiki/projects/<slug>.md")`), read-only. It has the
    kickoff: use it as the project’s kickoff (and a filled-in `## Fechamento` there also counts
    as a closed project). It does not: say the project has no recorded kickoff and build the
    problem and solution with the owner from the sources before continuing; in step 9 that
    kickoff goes into the `kickoff` field, marked "rebuilt at closing, on DATE".
- History, read-only: `tracker_list_project_updates(slug, limit=200)`;
  `tracker_list_actions(project=<slug>, status=all)`; `tracker_list_decisions(project=<slug>,
  status=all)`; `wiki/projects/<slug>.md`, `wiki/meetings/` and `wiki/daily/` of the person’s
  brain that mention the project; the kickoff’s links (documents, technical tracker, chat
  channel).

## 2. Was the problem solved?

Build it from what you read and ask the owner **in a single message** for what is missing, with
your proposal already filled in for them to correct:

- **Kickoff problem**: one or two lines, as written (with the number, if there was one).
- **Situation today**: the same problem now, with evidence and source; the number before and
  after when available. Without a source, ask; do not infer it was solved because deliveries
  shipped.
- **What was delivered**: 3 to 6 blocks against the `Proposed solution`, one or two lines each.
  A relevant deviation comes with one line on why.
- **Verdict**: `resolvido`, `parcialmente resolvido` or `não resolvido`. Solved only with
  evidence that the kickoff’s pain is gone or fell to the expected level; deliveries without
  evidence of effect = partially. When in doubt, propose the worse and say why.
- **What is left to solve it** (partial or not solved): what remains and where it goes
  (step 5).

## 3. Results

For each expected result of the kickoff (and of the project’s `expected_results` in the
tracker):

| Indicator | Baseline | Target | Measured | Source | Measurement date | Re-measure on |
|---|---|---|---|---|---|---|

- **Measured now**: from the data source the company uses or the one the owner points to; each
  number with the link to where it came from.
- **A project without a success metric**: define it with the owner now (indicator, source,
  baseline and target) and record in the closing: "metric defined at closing, on DATE". Do not
  judge the owner.
- **Cannot be measured yet** (a slow effect): agree with the owner when to re-measure (30, 60
  or 90 days) and who measures after the end (default: the owner of the resulting process,
  otherwise the project owner). In step 9 this becomes a tracker action with a deadline.

## 4. Legacy: processes and rules

- **Processes**: what the project created or changed in how work is done. Each one becomes (or
  updates) a page in the Playbook’s `wiki/processes/<slug>.md`:
  - **named by subject, not by project**: the process continues after the project ends;
  - the **process owner** from now on (ask; do not assume it is the project owner);
  - `## Relacionado` with the project in the tracker (slug and link) and the link to the source
    material;
  - summarized steps; the detail stays in the linked material. Evidence per claim applies
    (`brain.md`): two independent sources, otherwise `(a confirmar)`.
  Before creating, check the Playbook’s `wiki/index.md`: if a page on the subject exists,
  update it.
- **Rules**: of the project’s decisions in the tracker, those that change a rule that holds for
  the company after the project ends: offer `/promote`’s **Decision made**, which puts the rule
  on the process or policy page, with the `D-NNNN` and the decider’s consent (if it is not the
  person, draft the request). Those valid only inside the project stay in the tracker; nothing
  to do.

## 5. Pending items

Each open action with `project=<slug>` needs a destination, proposed by you and confirmed by the
owner:

- **close** (`tracker_close_action` with `evidence` and `expect_title_contains`), if it is done
  (`done`, with the evidence) or lost its point with the end of the project (`wontfix` with `reason=perdeu_sentido`,
  saying why);
- **hand over** to another person (`tracker_update_action` with `waiting_on_email`);
- **move** to another project or to the process owner (`tracker_update_action` with `project` or
  `waiting_on_email`).

Never close and recreate (`tracker.md`). What is left to solve the problem and is not an open
action: becomes a new action, an item in another project, a new project suggestion
(`/new-project`) or is recorded as dropped, with the reason.

## 6. Lessons

Three to five lines: what to repeat and what to avoid in the next project. Facts, not judgment
of people. Nothing sensitive: whoever sees the project in the tracker reads the closing.

## 7. Material for humans

The closing in the tracker is the record for agents. For people:

1. **Ask for the materials that already exist**: final presentation, documents, folder,
   dashboards. Keep each link; the presentation goes at the top of the closing.
2. **If no material consolidates the project**, offer to generate a document through the
   person’s documents connector, in the folder the owner points to. Content: that of the
   closing, in language for someone who did not follow along, plus an index of the
   processes with links. Create it only in step 9, with approval.

## 8. Show everything and wait for approval

Show in one message: the whole closing, the new process pages or the diff of existing ones,
the final update, the tracker changes (status, destination of each action, re-measure actions,
the rebuilt kickoff, if any) and what goes into the person’s brain. What goes up does not come
down: wait for the owner’s approval.

The closing is markdown, in the project’s `closing` field:

```markdown
Closed on AAAA-MM-DD by <owner email>.
Material: [Final presentation](link) · [Consolidated document](link) · [Folder](link)

### Was the problem solved?
**Verdict: parcialmente resolvido.**
Kickoff problem: <one line>. Today: <situation, with number and source>.

### What was delivered
- **<Block>:** <one or two lines> ([material](link))
- Deviations: <what changed against the proposed solution and why>

### Results
| Indicator | Baseline | Target | Measured | Source | Date | Re-measure on |
|---|---|---|---|---|---|---|

### Legacy
- Processes: wiki/processes/<slug>.md — owner <email>
- Rules: <rule, in one line> in wiki/<processes|policies>/<slug>.md ([D-NNNN](link))

### Left for later
- <item> → <destination: OL-NNNN of <email> | project <slug> | dropped: reason>

### Lessons
- <line>
```

Facts only with a source throughout. An old project page in the Playbook is not touched: the
closing lives in the tracker.

## 9. Save

With approval, in this order:

1. **Playbook**, if the project left processes (step 4 of `/promote`, one commit, rereading
   first): process pages and `wiki/index.md` (new processes), message
   `processo: legado de <slug>`. No write permission: hand the finished pages to an admin,
   continue with the tracker and say in one line what is missing.
2. **Tracker**:
   - `tracker_post_project_update(slug, farol="done", summary=<verdict and 2 or 3 lines on what
     was delivered and the result>, next_focus=<scheduled re-measures, if any>,
     source="agent")`. A retroactive closing that already has a `done` update: do not post
     another;
   - `tracker_update_project(slug, closing=<the whole closing>, status="done")` (without
     `status` if it is already `done`), plus `kickoff=<the rebuilt kickoff>` when there is one;
   - the destination of each open action (step 5);
   - each re-measure: `tracker_create_action(type="loop", project=<slug>,
     waiting_on_email=<who measures>, requester_email=<project owner>, sev=3, due_at=<date>,
     title="Re-measure <indicator> for project <slug> and record it in the closing",
     context=<the kickoff target, how to measure and why it could not be measured yet>)`. Whoever
     re-measures records the number with `tracker_update_project(slug, closing=...)`, on the
     reread text.
3. **Rules accepted**: `/promote`’s **Decision made**, one at a time. A rule still waiting for
   the decider’s yes stays in the Legacy as `(waiting on <email>)`.
4. **Consolidated document** (if the owner asked): create it, put the link at the top of the
   closing and save it again (`tracker_update_project(slug, closing=...)`, on the reread text).
5. **The person’s brain**: `wiki/projects/<slug>.md` with `status: concluído`, the verdict and
   the paths, with the closing's ok (a page outside `autosave`, so it waits for the person's ok (`brain.md` → Automatic notes)); `wiki/log.md`:
   `## [AAAA-MM-DD] fechar-projeto | <slug>: <verdict>, N processes in the Playbook, N
   re-measures`, under `brain.md` → Automatic notes (with `autosave` `true`, write it and say so; otherwise show it and write it on a yes).
6. Answer in up to 4 lines: the project in the tracker (the `url`, if complete), the processes
   in the Playbook, the verdict and the re-measure dates. Folder on disk: the backup at the end of
   `brain.md`.

## Cancelled or interrupted project

Same flow. The verdict reflects the problem (usually `não resolvido`), the closing says why it
stopped (with a source) and what was delivered so far also becomes legacy, if it has value. In
the tracker, `status="done"` with the reason in the final update: the tracker has no cancelled
status; do not invent one.
