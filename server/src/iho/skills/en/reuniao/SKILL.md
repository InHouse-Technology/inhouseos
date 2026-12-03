---
name: meeting
description: Prepare a meeting (who attends, what is open with each one, pending decisions, the previous edition, a pre-read for the organizer) or ingest the notes of one that ended, one at a time or in a batch.
when: the person asks to prepare a meeting, build the pre-read, process or ingest a meeting’s notes, or types /meeting
aliases: prepare-meeting, pre-read
docs: brain.md, company.md, tracker.md, compass.md, projetos.md, armadilhas.md
---

# /meeting

Before reading people or content from connectors, follow the domain check and consent
in `company.md`: show the workspace, compare it with {{account_domains}} and wait for approval.
A different or unverifiable domain blocks reads and import offers.

The Playbook is not a place to search for sensitive matters (HR,
pay, health, personal life, 1:1s or offboarding). Do not run these searches; follow the
logging transparency and exclusions described in `company.md`.

Respond in the person’s language. Read this skill’s `docs` and those in `docs_to_fetch` (one by one, `os_get_skill` with `doc`), the brain’s `CLAUDE.md` and the
Compass (`compass.md`). Actions and decisions follow `tracker.md`: the tracker is the single
source, with no copy in the brain. Find out which meeting: the one the person named or the next
one on the calendar. Ask whether it is **before** or **after** when the time does not make it
obvious.

**Company layout:** the Playbook paths cited here are the default. If the Playbook
has a `CLAUDE.md` at its root, its folders, templates, index, log and page types prevail;
the rules on what may go up, consent and sensitive content still apply.

## Before

Read-only. Build a short brief:

1. Participants and, for each one: their page in `wiki/people/`, if any; open actions with them
   (`tracker_list_actions(waiting_on=<their email>)`); what the person owes them
   (`tracker_list_actions(waiting_on=<eu>, requester=<their email>)`). Without the tracker,
   say in one line that pending items were left out.
2. The meeting’s project or topic: page in `wiki/projects/` or `wiki/topics/` of the person’s
   brain; the project in the tracker (`tracker_list_projects`: kickoff and status); and the
   topic’s processes and policies in the Playbook (`brain_search(brain="company",
   query=<topic>)`), with the rules in force. Old decision or project pages in the Playbook are
   a historical archive: context only, read-only.
3. The previous edition of the same meeting in `wiki/meetings/`: decisions and what was left to
   do.
4. `tracker_list_decisions` with each participant as `decider`.
5. Recent emails and threads with these participants that have not become a page yet.
6. **Projects**: if it is the project follow-up meeting (or an area’s meeting with projects on
   the agenda), `tracker_project_report` and the **Project meeting report** outline in
   `projetos.md`. A project on another meeting’s agenda: its latest update
   (`tracker_list_project_updates(slug, limit=1)`).

Deliver: **suggested agenda**, **what to follow up**, **what to decide** and **what I
promised**. Tracker lists come without `context`. Once you have picked the items that go on the
agenda (usually few), pass `include_context=true` with the same filter only for them and use the
why and, for decisions, the options; the rest goes in by title (`tracker.md` → Read the
`context`). Write nothing to the brain besides `wiki/log.md` unless the person asks to save the
brief.

### Pre-read

If the person **organizes** the meeting and it is 2 business days away or more, the brief
becomes a pre-read (`compass.md` → Management signals). If the Playbook has a pre-read
process in `wiki/processes/` or an outline in `wiki/rituals/`, follow it and say which. Offer,
and only with approval:

1. Save the brief in `wiki/meetings/AAAA-MM-DD-<slug>.md` under `## Pré-leitura`, with the
   agenda, context for each item, the decisions the meeting needs to make and what each
   participant needs to bring. Facts only with a source (`armadilhas.md`); an item without a
   source becomes a question.
2. Draft the message to circulate in the meeting’s channel or thread, short, with the pre-read
   text or the document link, asking for comments by the day before. The person sends it.
3. Record `tracker_create_suggestion(kind=pre_read, rule=pre-leitura)` and the outcome when
   they say whether they sent it.

A meeting the person does not organize: the brief only; if no pre-read came from the
organizer, say so in one line.

## After

Before editing a brain file: `armadilhas.md`.

1. Official notes source at {{company}}: {{meeting_notes}}. Find the meeting’s notes (created on
   the date, title with the meeting’s name). Another notes source the person has only
   complements: the official one wins, and what comes from the other is marked in `sources`.
   Only the other source: use it, mark it and note on the page that official notes do not
   exist. No notes: say so and offer to try later. Never ask anyone to install or pay for a
   notes tool.
2. Follow this server’s `ingest` (`os_get_skill(name="ingest")`) with that source: discuss,
   then write `wiki/meetings/AAAA-MM-DD-<slug>.md`.
3. Decisions made in the meeting: `tracker_decide(decision_id, outcome,
   expect_question_contains)` if they were already in the tracker; otherwise only the page’s
   `## Decisões`, with who decided. A decision that changes a company rule or sets the direction
   for the period: offer `/promote`, which takes the rule to the process or policy, or suggests
   the Compass.
4. Commitments made become actions (`tracker_create_action`, `waiting_on_email` of who
   promised, `requester_email` of who asked), following `tracker.md`: a short title, and in
   `context` what was agreed and why, with the meeting page as the origin (a link, without
   pasting the notes).
5. A 1:1 meeting, or one that touches HR, pay, health or personal life: `sensitive: true` in
   the frontmatter; in the tracker, a neutral title and a `context` without what was said.
6. Note on the page whether there was a pre-read (`pre_leitura: sim | não` in the
   frontmatter). If the Playbook has a pre-read process marked active and the person
   organized the meeting without one: `tracker_record_event(kind=process_deviation)`, without
   judgment.
7. `wiki/log.md`: `## [AAAA-MM-DD] reuniao | <title> | N decisions, N actions`.

## After, in a batch

`/weekly`, `/morning` and `/wrap-up` ingest meetings **with notes but no page** without the
person having to remember to run `/meeting`. When the person asks for the batch here, or one of
those skills sends them here, follow these steps.

**Why:** the skills’ window moves, notes do not. Notes sometimes arrive hours later; if the
criterion were only "meetings in the window", a late note would never be seen again.

1. **Which**: the union of two lists over the **last 7 calendar days** (in `/weekly`, since the
   previous week’s Monday), regardless of the caller’s window:
   - calendar events the person accepted or organized, already over, with another participant
     (excluded: focus time, personal blocks, declined events);
   - meeting notes without a matching event, created in the period.
   Remove what already has a page in `wiki/meetings/` with the same date and title (check the
   frontmatter, not only the file name) and what has a `sem notas` or `sem ingest` line in
   `wiki/log.md`.
2. **Source**: step 1 of **After**. No notes yet: write nothing; list it under "no notes yet"
   and the next skill tries again while the meeting is within 7 days. Three attempts without
   notes: ask once whether it was recorded and, if not, note `sem notas` in the log. A meeting
   the person does not want ingested: `## [AAAA-MM-DD] reuniao | <title> | sem ingest (a
   pedido)`.
3. **Proposal, one per meeting, short**: 3 to 5 takeaways, decisions made (with who decided),
   commitments with an owner (the tracker action it would become, with title and `context`)
   and what is `info` or `noise`. 1:1, HR, pay or personal: mark it `sensitive` and say so.
   Facts only with a source.
   A meeting from earlier days: say the date.
4. **One approval for the batch**: the person approves everything, per meeting, or cuts items.
   Only then write, following steps 2 to 6 of **After**.
5. One line in `wiki/log.md` per ingested meeting: `## [AAAA-MM-DD] reuniao | <title> (lote
   do <bomdia|fechamento|sextou>) | ...`. The backup is left to the end of the calling skill.

**In `/morning` the batch comes first, without the page approval.** The brief runs the batch
before collecting, so what came out of the meetings already enters the day's queue. There the
proposal (step 3) and the batch approval (step 4) apply only to the tracker: the page,
`raw/meet/` and the frontmatter (steps 2 and 6 of **After**, without the `ingest` discussion)
are written directly, and the commitments and decisions (steps 3 and 4 of **After**) enter the
brief as new items, waiting for approval there. A sensitive meeting follows this whole batch,
with a proposal and approval before anything is written.
