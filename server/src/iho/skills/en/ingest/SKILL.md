---
name: ingest
description: Ingest a source with evidence for each claim, record decisions made, offer promotion and update people and projects. Propose before writing.
when: the person asks to ingest a source, brings a link or text for the brain, or types /ingest
aliases: ingerir
docs: brain.md, company.md, tracker.md, compass.md, armadilhas.md
---

# /ingest

Respond in the person’s language. Read this skill’s `docs` and those in `docs_to_fetch` (one by one, `os_get_skill` with `doc`), prepare as described in
`brain.md` and read the brain’s `CLAUDE.md`. Without a brain, analyze and propose,
but do not write until it exists.

## 1. Read and classify

Before reading through a connector, follow the domain check and consent in `company.md`.
Compare account/workspace metadata with {{account_domains}}; an external person never
imports company sources through their own accounts, following `company.md`.
Read only the authorized source in the verified workspace, or the supplied text.
Preserve the original conversation or document’s identity and link, if available.
Pasted text without an identifiable origin does not become two sources: record the
limitation. Classify each item using the schema’s table, with people, project and
severity/priority. Actions require an explicit request or promise to someone;
check the tracker for duplicates as described in `tracker.md`.

Read relevant pages before proposing updates. For topics/processes, look for existing
evidence and check that it supports the same claim and comes from a different
conversation or document. Two messages in one thread, copies and summaries of it
are **one source**. Ingesting one source alone does not confirm topic/process facts:
with one, cite it and mark **`(a confirmar)`**. People and meetings retain the one-source
rule. Without a source, do not state it as fact; deductions carry `(inferido)`.

Topic/process examples:

- `The pilot runs weekly (a confirmar). [[raw/chat/thread-piloto]]`
- With an independent document also supporting the claim:
  `The pilot runs weekly. [[raw/chat/thread-piloto]] [[raw/drive/plano-piloto]]`
- In the meeting: `The group proposed a weekly pilot. [[raw/meet/2026-11-02-piloto]]` (one is enough).

## 2. Propose and wait

Present classified items, pages and passages you intend to create/change, the sources
for each claim and `(a confirmar)` markers, plus proposed tracker operations (actions and
decisions with a short title and a `context` that cites this source without pasting it;
`tracker.md` → Short title, explanation in `context`).
Include updates to each involved person’s page in `wiki/people/` and project pages in
`wiki/projects/`, if any. Read existing pages and propose passages with context and links
to the ingested source, without creating duplicates.
If the source contains a decision **already made**, propose recording it in `## Decisões`
on the page, with the date, who decided and evidence. Do not treat it as an open decision.
If it changes a company rule or sets the direction for the period, offer `/promote`; to
proceed, read `os_get_skill(name="promote")` and respect the decider’s consent and the exclusion
of sensitive content. The rule goes to the process or policy page, never to a decision page in
the Playbook.
If replacing an entire page, also show the `supersedes` / `superseded_by` relationship
in the format from `brain.md`. Preserve the old page.
**Wait for approval before writing.** Do not promote to the Playbook on your own initiative.

## 3. Write what was approved

Reread passages before editing, pass `base_head` and follow `armadilhas.md`.
Store the source in `raw/<fonte>/AAAA-MM-DD-<slug>.md` without editing existing dumps;
the server applies redaction and redacted values must not be reconstructed.
Update approved pages and the index, citing evidence for each claim. Remove
`(a confirmar)` only with a second independent source. Sensitive meetings carry
`sensitive: true`; preserve source privacy.

Record approved decisions already made in `## Decisões` on the source page, with the date,
who decided and evidence. Also update approved passages in `wiki/people/` for each
involved person and in `wiki/projects/` for related projects, if any.

Execute approved tracker operations with their fields and guards; without the tracker,
use `## Para o tracker` in the daily note. Cite IDs with link and title; do not create
a local tracker copy. Record suggestions and outcomes as described in `tracker.md`.
Read back to verify, and append to `wiki/log.md` a line
`## [AAAA-MM-DD] ingest | source: N items, N claims to confirm`.
With a folder on disk, back up as described in `brain.md`; through the server, writes
are already persisted. Do not send messages: the person sends them.
