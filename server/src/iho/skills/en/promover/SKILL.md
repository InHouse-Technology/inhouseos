---
name: promote
description: Promote an item from the person’s brain to the Playbook ({{company}}’s shared knowledge): a process, a policy, the rule that came out of a decision made, a ritual or the owner of something. A decision becomes a rule on the process or policy page, with the tracker record as the why; direction goes to those who publish the Compass; what is temporary stays in the tracker. Asks the decider for consent and never promotes sensitive content.
when: the person says "promote", "promote to the Playbook", "move this to the Playbook", "this belongs to the company" (or still "move this to the Handbook" / "move this to the company brain"), or types /promote; or another skill found a decision or process that applies to everyone
aliases: promote-to-company, share-with-company
docs: brain.md, company.md, tracker.md, compass.md, armadilhas.md
---

# /promote

The Playbook is not a place to search for sensitive matters (HR,
pay, health, personal life, 1:1s or offboarding). Do not run these searches; follow the
logging transparency and exclusions described in `company.md`.

What goes up stops being the person’s and becomes {{company}}’s: every active member reads the
Playbook. Respond in the person’s language. Read this skill’s `docs` and those in `docs_to_fetch` (one by one, `os_get_skill` with `doc`) and the `BRAIN.md`
of the person’s brain. Nothing goes up without their approval; what goes up does not come down.

**Company layout:** the Playbook paths cited here are the default. If the Playbook
has a `CLAUDE.md` at its root, its folders, templates, index, log and page types prevail;
the rules on what may go up, consent and sensitive content still apply.
Decision and project folders (`wiki/decisions/`, `wiki/projects/` or the ones the Playbook’s
`CLAUDE.md` declares) are a historical archive: read them, never write to them
(`company.md` → Decisions and projects).

## 1. What goes up and whether it may

Identify the item: the page, section or excerpt the person pointed to, or what the calling
skill identified. Classify it and apply the rule:

| Type | Rule | Where, in the Playbook |
|---|---|---|
| New or changed process | always goes up; needs an owner (`owner`) | `wiki/processes/<slug>.md` |
| New or changed policy (what is and is not allowed, who approves what) | always goes up; needs an owner | `wiki/policies/<slug>.md` |
| Decision made | follow **Decision made**, below: it becomes a rule in the Playbook, a suggestion for the Compass or stays in the tracker | depends on the type |
| Owner of a process, policy or system | always goes up, in the `owner` of the page they own | the item’s page |
| Company ritual (recurring meeting): goal, cadence, owner, participants, decision it produces | always goes up | `wiki/rituals/<slug>.md` |
| Project: kickoff, owner, people, status, closing | not for here: it lives in the tracker (`/new-project`, `/project-update`, `/close-project`). A process the project created goes up as a process | — |
| Meeting, thread or email content | never raw; only the synthesis that became one of the types above | — |
| A `sensitive: true` page or item (1:1, HR, pay, health, personal life) | **never**. Say so and stop | — |
| Action or pending item | not for here: it already lives in the tracker | — |
| Org chart, setup policies (`wiki/policies/connectors.md`, `wiki/policies/privacy-exit.md`), Compass, `settings.json`, `skills/` | not for here: only an admin changes them, through setup-os, `/compass` or by hand | — |

### Decision made

A decision is a tracker record (who decided, when, outcome, visibility), not a Playbook page.
The Playbook keeps only the rule that came out of it, inside the process or policy it belongs
to; whoever reads the process sees today’s rule, and the `D-NNNN` says why and since when.
Never create a decision page.

1. **Record in the tracker.** Find the decision (`tracker_list_decisions`, by the question, the
   decider and the project). Open: propose `tracker_decide(decision_id, outcome,
   expect_question_contains)` with the outcome and the evidence. Missing: propose
   `tracker_create_decision` (short question, `context` with the why and where it was made,
   `decider_email`, `visibility`, `project` if it belongs to a project) and `tracker_decide` right after. Save with the person’s approval, under the
   rules of `tracker.md`; keep the `D-NNNN` and its link.
2. **What it changes.** Propose the type and ask the person **in a single message** (it can be
   more than one):
   - **It changes a rule that holds from now on** (how a process is done, what a policy
     allows, who approves what): it goes to the Playbook as a rule (item 3).
   - **It sets the direction for the period** (focus, goal, what stays out): it belongs to the
     Compass, and only those who publish the Compass write it. Do not write the Playbook or the
     Compass. If the person can publish (`iho_whoami.compass_editor`), offer `/compass`;
     otherwise draft the message to whoever publishes (C-level or whoever the Compass names),
     which the person sends. Mark the destination (step 5) and stop.
   - **Temporary, or valid only inside a project** (e.g. "product X free in November"): it
     stays in the tracker, with `project=<slug>` when it belongs to a project. Nothing goes up:
     mark the destination (step 5) and stop.
3. **Rule in the Playbook.** **Ask whoever decided** whether the rule may go to the Playbook
   and wait for a yes. If the decider is not the person, they ask; the agent drafts the
   request, does not send it. With the yes, follow steps 2 to 5 with the page of the process,
   policy or ritual the rule belongs to; if none fits, propose a new policy in
   `wiki/policies/<slug>.md`.

If the decider says **no**: `tracker_record_event(entity_type=decision, entity_id=<id>,
kind=decision_not_shared)` without content, and stop; a `wiki/log.md` line about it follows
`brain.md` → Automatic notes (with `autosave` `true`, write it and say so; otherwise show it and write it on a yes). If the decision
came from an agent suggestion, record `tracker_suggestion_outcome(ignored)`.

## 2. What already exists

Read the Playbook’s `wiki/index.md` (`brain_read(brain="company", path="wiki/index.md")`)
and look for a page on the same subject (`brain_search(brain="company", query=<topic>)`). If the
Playbook has templates for the type (e.g. `wiki/processes/_modelo.md`), use them. A page on
the subject already exists: **update** that page, do not create another; old text stays
`~~struck~~` with `supersedes:` (`brain.md` → Page versions in search), except in the
`## Regras` section, where the rule’s line is replaced (git keeps the history). Keep the `head` from
`brain_status(brain="company")`: it is step 4’s `base_head`.

## 3. Write and show

Draft the new page or the diff of the existing one. Facts, no opinion, no raw source excerpt.
**Evidence per claim** (`brain.md`): in processes and topics, two independent sources per claim,
otherwise `(a confirmar)`; a deduction stays `(inferido)` or becomes an open question. Shareable
source: a link members can open, or "according to <email>, on DATE" when the source is the
person’s memory. Never cite a page of the private brain as a source: readers cannot reach it.
A wrong page in the Playbook contaminates everyone’s agent.

Frontmatter: `title`, `owner`, `created`, `updated`, `sources`, `status`.

**A rule from a decision**: one line in the page’s `## Regras` section (create the section,
right after the summary, if it does not exist), written as the rule holds today, in the present
tense, with the why at the end:

```markdown
## Regras
- Refunds above $500 need finance’s approval before they go out. Since 2026-11-03,
  [D-0042](<link>) (decided by <email>).
```

A rule that replaces another: swap the old line for the new one, with the new decision; do not
keep both, nor the old one struck. If the rest of the page contradicts the rule (a process step,
an example), fix that too and show the diff.

**Show the whole page and wait for approval.**

## 4. Publish

Reread the page you will update right before saving (`armadilhas.md`).

1. `brain_push(brain="company", files=[{path, content}, {path: "wiki/index.md", content}],
   message="<tipo>: <summary>", base_head=<head from step 2>)`, one commit with the page and
   the index updated in the right section (an existing page with no new page: the index does not
   change). `<tipo>`: `processo`, `politica`, `regra` (with the `D-NNNN` in the summary), `rito`.
   An existing page: the whole file, built on the text you just read, never rewritten from
   memory.
2. Errors:
   - `conflict: true`: someone saved first; nothing was written. Reread, redo the edit on the
     new text and save with the new head. Never overwrite or drop `base_head`.
   - `admin_only` or `forbidden_path`: the person does not write that Playbook path. Say
     so in one line, hand over the finished page and say who can publish: an admin, or someone an
     admin let write the Playbook (`brain_grant`). Do not try another route.
3. Check by reading (`brain_read(brain="company", path=...)`) and report the commit in one line.

## 5. Close in the person’s brain

1. On the source page: frontmatter `promoted: company/<path>` and `updated: today`; in the
   body, the page’s path in the Playbook. A decision: on its line in `## Decisões`, the
   destination, so `/lint` does not propose it again: `_destino: regra em company/<path>_`,
   `_destino: Compass, sugerida a <email> em DATE_` or `_destino: tracker, D-NNNN_`.
2. If it came from an agent suggestion: `tracker_suggestion_outcome(followed)`.
3. `wiki/log.md`: `## [AAAA-MM-DD] promover | <slug> → company/<path>`, under `brain.md` → Automatic notes (with `autosave` `true`, write it and say so; otherwise show it and write it on a yes).
4. Folder on disk: the backup at the end of `brain.md`.
