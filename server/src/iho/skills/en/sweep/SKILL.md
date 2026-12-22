---
name: sweep
description: Scan sources (chat, email, calendar, documents) since the last sweep, classify each item and propose actions, decisions, closures and wiki pages for approval.
when: the person asks for a sweep, a scan, "what is still open", or types /sweep
aliases: varredura
docs: brain.md, company.md, tracker.md, compass.md, armadilhas.md
---

# /sweep

Before reading people or content from connectors, follow the domain check and consent
in `company.md`: show the workspace, compare it with {{account_domains}} and wait for approval.
A different or unverifiable domain blocks reads and import offers.
A source this ritual could not read (no connector in this session, or a domain that blocks it) is
named in one short line at the top: “Not read today: Gmail”. No instruction to connect it and no
link, and it is not repeated inside the sections; how to connect is answered when the person asks
(`company.md`).
For external people, skip collecting company sources through their own accounts and
continue with the accessible brain and tracker; do not demand required connectors.

The Playbook is not a place to search for sensitive matters (HR,
pay, health, personal life, 1:1s or offboarding). Do not run these searches; follow the
logging transparency and exclusions described in `company.md`.

Respond in the person’s language. Read this skill’s `docs` and those in `docs_to_fetch` (one by one, `os_get_skill` with `doc`). Before collecting, follow
`company.md` for company connectors/policies and `compass.md` for the current Compass.
Prepare as in `/goodmorning` (`brain_status`, `BRAIN.md`, login email). Read `os_get_compass`
before prioritizing findings (`compass.md`), and the org chart and confirmed connector
list in the Playbook (`company.md`). {{connectors}} is only a fallback when no list
exists; report a source with no connector in one line.
Respect source exclusions in ## Fontes, including DMs and meetings.

**Window**: from the last `## [` line with `sweep` in `wiki/log.md` until now. The person
may specify another (“last 30 days”, “since Friday”). **Sources**: those in `## Fontes`
in `wiki/people/<e-mail>.md`; without the page, ask which channels, emails and calendars
to include. Never expand scope without confirmation and a workspace check.

## 1. Collect

- **Chat**: in each listed channel, the person’s messages within the window. For each
  request or question, read the thread and check whether the recipient replied.
  Also DMs with requests to or from the person.
- **Email**: threads where they sent something without a reply, or received a request
  and did not answer.
- **Calendar**: meetings within the window without a page in `wiki/meetings/`, and their
  notes ({{meeting_notes}}).
- **Tracker**: `tracker_list_actions(requester=<eu>, status=open)`. For each action,
  check its source for a reply after `asked_at`. The list comes without `context`; pass
  `include_context=true` only if, for some of them, the title and source are not enough to
  know what is expected (`tracker.md` → Read the `context`). Without the tracker, say in one
  line that this could not be checked.

## 2. Classify

Use the classification table in the brain’s `BRAIN.md`. For each item: type, people,
project (slug, if possible), severity or priority, and a one-line description.

`open-loop` and `commitment` require an explicit request to a named person (or a promise
to someone), still unanswered (`tracker.md` → Rules). Conversations resolved on the
spot, vague channel requests, plan items and inferred obligations are `info` or `noise`.
Before proposing, look for the same item in the tracker
(`tracker_list_actions(waiting_on=<quem deve>)`): if it exists, use a note or update (the
`context` changes only if the why changed), not a new action.

For each claim destined for a topic/process, group evidence by original conversation
or document (`brain.md` → Evidence for each claim). Require two independent supporting
sources; two messages in one thread or a summary of it count as one. With only one,
propose the claim with its citation and **`(a confirmar)`**. Do not remove the marker
from an existing claim until a second independent source is found. People and meetings
retain the one-source rule. Example: `The pilot runs weekly (a confirmar).
[[raw/chat/thread-piloto]]`; only with a confirming independent document:
`The pilot runs weekly. [[raw/chat/thread-piloto]] [[raw/drive/plano-piloto]]`.
Without a source, do not present it as fact.

## 3. Present and wait

Read the current Compass and order proposals by its criteria before presenting them.
For each item drawn from a source, link to it inline or name the source (`brain.md` → Source links).
Cite existing tracker items in the format from `tracker.md` → Cited items include their title.

- **Close**: actions with evidence of a reply, citing the message that resolves it (`evidence`).
- **Open**: new actions and commitments with `tracker_create_action` fields: short title,
  `context` (why, where it came from, with a link, what was already tried), assignee’s email,
  severity, source, deadline, project (`tracker.md` → Short title, explanation in `context`).
  Multiple deliveries: one action per delivery. External blocker: `waiting_external` and `review_at`. Only the owner changed: update.
- **Decide**: new decisions with the short question, the `context` (the options and what
  happens after each), `decider_email`, deadline and priority.
- **Technical**: `technical` items with a suggested title for the person’s technical tracker.

Also: meetings to ingest and people, project, topic or process pages to create or change,
with `(a confirmar)` claims and each claim’s sources visible in the proposal.
**Stop here and wait for approval.** The person may cut items, change severity or correct responsibility.


The server redacts CPF (Brazilian taxpayer IDs), phone numbers, cards and personal email
in `raw/` before persistence, according to company policy, using `[cpf]`, `[telefone]`,
`[cartao]` and `[email-pessoal]`. Do not reconstruct or reintroduce redacted data,
including in the wiki. If you need a person’s contact information, link to the original
source rather than copying it.

## 4. Write

Only what was approved, after `armadilhas.md`:

1. `raw/<fonte>/AAAA-MM-DD-<slug>.md` with a copy of each new thread or email.
2. Tracker: `tracker_create_action` (with the approved title and `context`), `tracker_close_action`,
   `tracker_bump_action`, `tracker_create_decision` (cite the decision in the same format on the originating page).
   Without the tracker: `## Para o tracker` in today’s `wiki/daily/`.
3. Each proposed item approved, changed or cut: `tracker_create_suggestion` and
   `tracker_suggestion_outcome` (followed, deviated, ignored).
4. Pages in `wiki/threads/`, `wiki/meetings/`, `wiki/people/`, `wiki/projects/`,
   `wiki/topics/`, `wiki/processes/`, and `wiki/index.md`, applying evidence for each
   claim. Record whole-page supersession only when that replacement was approved;
   preserve the old page and follow the format in `brain.md`.
5. `wiki/log.md`: `## [AAAA-MM-DD] sweep | sources since DATE: N items, N new loops, N
   closed, N decisions`.
6. Folder on disk: the backup at the end of `brain.md`.
