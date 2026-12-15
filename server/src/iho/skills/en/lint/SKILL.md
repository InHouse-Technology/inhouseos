---
name: lint
description: Review brain health, evidence for each claim, pending items, promotion, consistency, orphan pages and supersession. Only propose changes.
when: the person asks for a brain health review, a source check, or types /lint
aliases: revisar-brain
docs: brain.md, company.md, tracker.md, compass.md, armadilhas.md
---

# /lint

Respond in the person’s language. Read this skill’s `docs` and those in `docs_to_fetch` (one by one, `os_get_skill` with `doc`), prepare as in `brain.md`
and read the brain’s `BRAIN.md`. Perform a read-only review: do not automatically
correct pages, open actions or promote content.

Before checking external sources through a connector, follow the domain check and
consent in `company.md`. A blocked source remains unverifiable; do not read it.

## 1. Cover the scope

List pages with `brain_list` and paginate if truncated; read passages with `brain_read`.
Prioritize `wiki/topics/` and `wiki/processes/`, then people and meetings.
If using search to locate candidates, pass `include_superseded=true` so history is
not missed. Separate findings on current and superseded pages. If coverage is partial,
state what was read and what remains; do not declare the entire brain healthy.

Also read `wiki/daily/<today>.md`. If it already has **Saúde do brain** (or **Brain health**),
compare findings with that section. Group matching findings in one "already in today’s
brief" line; do not list them as new. Continue the remaining checks.

Read actions and decisions directly from the tracker: `tracker_list_actions(requester=<me>, status=open)`,
`tracker_list_actions(waiting_on=<me>, status=open)` and
`tracker_list_decisions(decider=<me>, status=open)`. Without the tracker, skip its checks
and say in one line that this part was not checked. Do not use `tracker_digest` for this review.

## 2. Evidence for each claim

For each topic/process, check the evidence for **every factual claim**, not just the
number of frontmatter links. Read available sources to check support and independence:
two different conversations/documents supporting the same claim. Two messages in one
thread, copies, forwards and summaries of the same original count as one source.
If you cannot verify a source or its independence, record that limitation without confirming it.

List **all claims with only one independent source**, including those already marked
**`(a confirmar)`**. If the marker is absent, propose adding it; do not invent a second
source. Also list unsourced claims. People and meetings retain their one-source rule;
other types retain their rules. Deductions marked `(inferido)` do not become confirmed facts.

Report format: page/line or section, claim, sources and original identities, independent
source count, marker present/absent, limitation and proposed correction.
Examples:

- `wiki/topics/piloto.md`: “Weekly pilot”; two messages from `thread-piloto` → **1 source**,
  no marker → propose `(a confirmar)`.
- `wiki/processes/deploy.md`: “Requires approval (a confirmar)”; one document → **1 source**,
  keep listed until corroborated.
- `wiki/people/ana.md`: “Pilot owner”; one cited conversation → rule satisfied.

## 3. Other pending items

Check frontmatter and broken links; `supersedes` / `superseded_by` fields with missing
targets, self-references or cycles need manual review without deleting history.
Check the tracker for open loops older than 30 days (`age_days`), excluding external waits
with a future `review_at`. Propose `tracker_close_action(status=wontfix, reason=perdeu_sentido)` with evidence
that the request no longer applies; age alone is not enough to close. List operations
still unexecuted in `## Para o tracker` after one day.
Preserve source privacy in the report and do not copy redacted data.

## 4. Additional checks

Every check only reports and proposes. Apply nothing without the person’s approval.

### Tracker

- Severity 1 action with more than 2 bumps: this is a priority problem. Propose escalation.
- Loop that is the person’s technical task: propose creating an issue in the person’s
  technical tracker and `tracker_close_action(status=moved)` with the issue link as evidence.
- Open decision with a `deadline` more than 7 days overdue: list for review.
- An action title or decision question longer than about 100 characters, or carrying the why
  and the history: propose the short title and the rest in `context` (`tracker_update_action` /
  `tracker_update_decision`; read the current `context` first, with `include_context=true`,
  only for those items).

### Wiki

- Request noted with "quem deve: ?", without an owner and outside the tracker: ask who owes
  it and propose creating the action, following `tracker.md`.
- Required connector pending in `## Fontes` on the person’s page: remind them with the path
  `/setup-brain` (`os_get_skill(name="setup-brain")`). Check requirements and applicable
  exceptions in company policy, as in setup and `company.md`. For external people,
  requirements become recommendations. Do not invent requirements or chase exempt connectors.
- File in `raw/` that no page in `wiki/` cites in `sources`: list the source without a page.
  `raw/sessoes/` is left out: it has its own check right below.
- Session drafts older than 2 days that were not organized yet (`brain.md` → Session drafts):
  a `raw/sessoes/AAAA-MM-DD.md` file dated before the day before yesterday that no `sessoes`
  line in `wiki/log.md` cites, or with lines after the last one read. List the file, the date
  and how many lines are left, and propose organizing it in the next `/goodmorning` (or in
  `/wrap-up`). Lint does not organize
  it.
- Short memory (`brain.md` → Short memory): `wiki/memory.md` over 3,500 characters in all
  (frontmatter included; say how many), with `updated` more than 7 days old or without a date,
  or with a `[[link]]` to a page that does not exist (look from `wiki/` and from the root).
  Propose the cut or removing the link; rewriting the whole file is left to `/wrap-up`. No
  file: propose creating it in the next `/wrap-up`.
- Page in `wiki/` with no incoming `[[link]]` from another page: list it as orphaned.
- Page without frontmatter `visibility`: propose filling it in following `brain.md`.
- 1:1 page without `sensitive: true`: propose adding the marker.

### Promotion

Check decisions made more than 7 days ago in `## Decisões`. Without a destination marker
(`_destino: …_` or the older `promoted:`), a `decision_not_shared` record or the "não
promovida" marker, propose `/promote`, one at a time: it asks whether the decision changes a
rule (it goes to the process or policy), sets direction (a suggestion for the Compass) or stays
in the tracker. A line marked "não promovida" already received the person’s answer and is not proposed again.
Do not propose promoting sensitive content. To proceed, read `os_get_skill(name="promote")`
and respect the decider’s consent.

When the person says the decision stays in their brain, mark the line with
`_não promovida: fica no second brain, decisão de @quem em DATA_`, as an approved response.
If there is a tracker decision, record `decision_not_shared` without content, following
`tracker.md`. Without the tracker, save the approved operation in `## Para o tracker`.

### Consistency

- Contradictions between pages: quote both sentences verbatim, with their paths.
- `wiki/index.md` out of date relative to existing files: propose updating it.
- `wiki/overview.md` with more than 10 ingests since its last rewrite: count from
  `wiki/log.md` and propose rewriting it. Without enough history, state the limitation.

## 5. Deliver and apply what was approved

Deliver findings and proposals. Apply only corrections the person approves, rereading
the passage with `base_head` as described in `armadilhas.md`; never remove `(a confirmar)`
by mechanically counting links. Tracker operations follow the fields and guards in
`tracker.md`, including evidence and `expect_title_contains` when closing.
Only record suggestions and outcomes after approval.
If approved writing occurred, verify the result and record in `wiki/log.md`:
`## [AAAA-MM-DD] lint | N achados, N corrigidos`. Follow the backup in `brain.md`.
A read-only review neither writes nor backs up.
