---
name: wrap-up
description: Close out the day. Changes since the morning brief, follow-ups sent, items to close with evidence, outcomes of today’s suggestions, meetings and session drafts to ingest and tomorrow’s deadlines; save the wrap-up in wiki/daily/.
when: the person says "wrap up", "close package", "end the day", "good night", "bye", "finish", or types /wrap-up or /close-package
aliases: close-package
docs: brain.md, company.md, tracker.md, compass.md, armadilhas.md
---

# /wrap-up

Before reading people or content from connectors, follow the domain check and consent
in `company.md`: show the workspace, compare it with {{account_domains}} and wait for approval.
A different or unverifiable domain blocks reads and import offers.

The Playbook is not a place to search for sensitive matters (HR,
pay, health, personal life, 1:1s or offboarding). Do not run these searches; follow the
logging transparency and exclusions described in `company.md`.

The partner to `/morning`: tie up the day’s loose ends so tomorrow’s brief starts clean.
Run only when requested. Respond in the person’s language. Read this skill’s `docs` and those in `docs_to_fetch` (one by one, `os_get_skill` with `doc`).
Before collecting, follow `company.md` for company connectors/policies and `compass.md`
for the current Compass.

Prepare as in `/morning` (`brain_status`, `CLAUDE.md`, login email). **Window**: since
the `## [TODAY] bomdia` line in `wiki/log.md`. Without a brief today, use the last
24 hours and say so in one line (do not open the brief now).

## Collect (read-only)

1. **Tracker**: `tracker_list_actions(requester=<eu>, status=open)`,
   `tracker_list_actions(waiting_on=<eu>, status=open)` and `tracker_list_decisions(decider=<eu>)`.
   **Do not call `tracker_digest`**: it counts as opening the daily brief.
2. **What the person sent today**: chat (their messages within the window) and sent
   emails. For each open action, whether they followed up (their message in the item’s
   thread after the brief) and whether a reply resolves the item.
3. **What arrived after the brief**: mentions, DMs and emails with direct requests within the window.
4. **Meetings with notes but no page**: today’s completed meetings and those from the
   last 7 days whose notes arrived after the brief. Official notes source: {{meeting_notes}}.
5. **Today’s suggestions without an outcome**: those from `## Posso fazer` and others
   recorded in today’s `wiki/daily/`. Do not ask about `nudge`, `close`,
   `confirm_assignment`, `external_review` and `decide` when the person already changed
   the tracker item: the outcome is inferred.
6. **Tomorrow**: their commitments and decisions due tomorrow; tomorrow’s meetings
   they organize that lack a pre-read.
7. **Project update**: `tracker_list_projects(status="active")`, projects they own with
   an update `due` or `late`, or a deadline by tomorrow. The day just happened: this is
   the best time to draft it.
8. **Brain**: `- [ ]` lines in `## Para o tracker` in `wiki/daily/`; replay those you can.
9. **Session drafts**: what is left to organize in `raw/sessoes/`, every pending file and
   not only today’s, following `brain.md` → Session drafts.
10. **Company sections**: each item of `company_sections` from `os_get_skill`, in order, by the
   rule in `company.md` → Running a section, with the wrap-up's window. Read-only.

## Present

Keep it short, every tracker item with ID and title:

1. **Closed today**: what was resolved in the tracker and wiki today.
2. **Follow-ups sent**: those they sent; propose `tracker_bump_action` for each.
3. **Ready to close**: items with evidence of a reply, the proposed `tracker_close_action`
   and evidence (link or quote). Evidence covers only part: rename or split
   (`tracker.md` → Partial delivery), never close the whole item. The title and source are
   usually enough; pass `include_context=true` only for an item where you cannot tell whether
   the reply closes what was asked.
4. **Arrived after the brief**: classified as in `/sweep`, with the proposed entry (short
   title and `context`).
5. **Meetings without pages**: a short proposal per meeting and one approval for the
   batch. No notes yet: who is needed; tomorrow’s brief tries again.
6. **Session drafts**: one short proposal per line (the passage and its target page, the
   tracker proposal, or "no destination") and one approval for the batch, following
   `brain.md` → Session drafts. A decision only discussed does not become a decision. Nothing
   pending: the section is omitted.
7. **Suggestions without outcomes**: one line each for the person to answer.
8. **Project update**: a ready draft (what changed, blockers, next step), overdue first.
   They confirm or adjust, and the agent posts it.
9. **Tomorrow**: what is due and what needs a pre-read.

**Company sections** (`company_sections`) go right after this outline's `after_title` section
(`topo`: right after the title), with their `title` and the format of their Present; an empty
one is omitted. **Hidden sections** (`hidden_sections`): one that applies today to the person is
omitted without comment, with the collection that only serves it; the core (domain check,
privacy, never sending, approval before writing, the `wiki/log.md` line) never hides. If
`company_skill_warnings` came (admins only), one line at the end: how many were left out and the
files.

**Discuss before writing.** Nothing enters the tracker without approval, item by item
or as a batch. “Disappeared from my watch list” closes nothing.


The server redacts CPF (Brazilian taxpayer IDs), phone numbers, cards and personal email
in `raw/` before persistence, according to company policy, using `[cpf]`, `[telefone]`,
`[cartao]` and `[email-pessoal]`. Do not reconstruct or reintroduce redacted data,
including in the wiki. If you need a person’s contact information, link to the original
source rather than copying it.

## Write

With approval, and after `armadilhas.md`:

- Tracker: `tracker_bump_action`, `tracker_close_action` (with `expect_title_contains`),
  `tracker_create_action` for arrivals (with the approved title and `context`),
  `tracker_suggestion_outcome` for each answered
  outcome, `tracker_post_project_update` for the confirmed update. Reassignment is an update.
- Meetings: page in `wiki/meetings/`, notes in `raw/meet/`, actions and decisions in the tracker.
- Session drafts: the approved pages, `wiki/index.md` and tracker operations, and the
  `sessoes` line in `wiki/log.md` with the files and lines read, following `brain.md` →
  Session drafts. The file in `raw/sessoes/` stays as it is.
- Tracker unavailable: approved operations go in `## Para o tracker` in today’s `wiki/daily/`.
- `wiki/daily/AAAA-MM-DD.md`: append `## Fechamento` with three short blocks, **Fechou**
  (closed), **Ficou aberto** (still open, with whom it depends on) and **Amanhã**
  (tomorrow), and each company section's Write under its title. This is the next brief’s first
  input. Without a daily page, create one with just this section.
- `wiki/log.md`: `## [AAAA-MM-DD] fechamento | N closed, N follow-ups recorded, N new,
  N suggestions answered; pending: <most important item>`.
- Folder on disk: the backup at the end of `brain.md`.
