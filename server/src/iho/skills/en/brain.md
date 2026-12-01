---
title: Second brain on the server
---

# Second brain

Each person’s second brain is a git repo on {{company}}’s InHouseOS server
({{server}}). The repo comes from the login: `brain_*` tools reach only the caller’s
brain, and nobody reads another person’s. Every server write is already a commit;
there is no backup step afterward.

## Before anything else

`brain_status`. If the brain does not exist, say so in one line and offer to create it
now (`brain_bootstrap`, from the template; the person’s “go ahead” is approval).
Without a brain, the skill continues with what does not depend on it (calendar, chat,
email, tracker), uses a 24-hour window, and writes nothing to the brain until it exists.

Then read the brain’s `CLAUDE.md` (`brain_read(path="CLAUDE.md")`): its schema,
classification table and the person’s rules. Personal rules take precedence over the
skill’s defaults.

## Which route

During /setup-brain, use server tools for every step, including sweep and the first
daily brief, even with an open local folder. Reconcile pending local changes first;
do not write over them or switch modes. Afterward, refresh the folder before returning
to the local workflow below. No terminal command is required for onboarding.

| Where the session runs | Route |
|---|---|
| Chat without a shell (claude.ai, Cowork, ChatGPT) | **through the server**, passage by passage (table below) |
| Agent with a shell and the brain folder open (Claude Code, Codex) | files on disk, with `grep` and line-based reads; backup through `brain_upload_link` at the end |

Never load the entire brain into the conversation: it grows every week and exceeds
hundreds of thousands of tokens. `brain_pull` is only for a small file you know you need in full.

## Through the server

| On disk | Through the server |
|---|---|
| `ls`, `find` | `brain_list(prefix, depth)`; start with `depth=2` |
| `grep -rn` | `brain_search(query, prefix, context)`; case- and accent-insensitive; `files_only=true` to locate files only |
| read, `head`, `tail` | `brain_read(path, offset, limit)`; a negative `offset` reads from the end |
| `>>` at the end of a file | `brain_append(path, text, message)` |
| edit a passage | `brain_edit(path, old, new, message)`, with `old` read first through `brain_read` |
| create a file (daily note, page) | `brain_push(files=[{path, content}], message)` with only that file |

Reading route: `wiki/index.md` through `brain_read` to find the page; `brain_search`
for a name, `OL-NNNN` or topic; `brain_read` only for the passage found. The log’s last line:
`brain_read(path="wiki/log.md", offset=-10)`.

`brain_edit` and `brain_push` accept `base_head`: the `head` you read. If another session
wrote in the meantime, nothing is written and the response says what changed; reread and redo the edit.


The server redacts CPF (Brazilian taxpayer IDs), phone numbers, cards and personal email
in `raw/` before persistence, according to company policy, using `[cpf]`, `[telefone]`,
`[cartao]` and `[email-pessoal]`. Do not reconstruct or reintroduce redacted data,
including in the wiki. If you need a person’s contact information, link to the original
source rather than copying it.

## Files the skills use

| File | Purpose |
|---|---|
| `CLAUDE.md` | brain schema and personal rules |
| `wiki/log.md` | one line per operation, append-only: `## [AAAA-MM-DD] <operação> \| <resumo>` |
| `wiki/daily/AAAA-MM-DD.md` | daily brief and wrap-up; derived content, written directly by the skill |
| `wiki/people/<e-mail>.md` | the person’s own page: channels and sources in `## Fontes` |
| `wiki/me/connectors.md` | private connector status: connector, status (`connected`, `missing`, `excepted`), checked (`YYYY-MM-DD`) and exception reason |
| `wiki/meetings/`, `wiki/people/`, `wiki/projects/`, `wiki/threads/`, `wiki/topics/`, `wiki/processes/` | wiki pages |
| `raw/<fonte>/AAAA-MM-DD-<slug>.md` | immutable copy of each ingested source; never edited |
| `raw/sessoes/AAAA-MM-DD.md` | the day's draft that sessions fill by appending only; see **Session drafts** |

New pages have frontmatter with `title`, `visibility: private` and, for 1:1s, HR,
compensation, health or personal life, `sensitive: true`.

## Session drafts

In every conversation (the server instructions say so), a session notes what the conversation
produced without asking for approval, by appending only (`brain_append`), in
`raw/sessoes/AAAA-MM-DD.md`: one line per subject, `- [repo or topic] short text`, with a link
or source, saying whether a decision was taken or only discussed. It is a raw source like the
rest of `raw/`: once written, a line is not rewritten or deleted (the person's removal request
still applies). Who organizes it: `/morning` (earlier days), `/wrap-up` (today's too) and,
over the week, `/weekly`; `/lint` only points out what fell behind.

**What is left to organize.** Each run appends a `sessoes` line to `wiki/log.md` with the files
and the lines read (format below). Find those lines with
`brain_search(query="] sessoes |", prefix="wiki/log.md")` and the files with
`brain_list(prefix="raw/sessoes/")`. Pending is any file no `sessoes` line cites and, in a file
already cited, whatever comes after the last line read (today's file grows until the end of
the day). Read only what is pending, with `brain_read` and `offset`.

**Organize, line by line.** Classify each line with the `CLAUDE.md` table and read the target
page before proposing:

- A new fact about a person, project, client or topic, and a delivery (PR, deploy, with a
  link): the passage on the right `wiki/` page (person, project, topic, meeting), citing
  `[[raw/sessoes/AAAA-MM-DD]]` next to the statement. A draft line is one source: in topics and
  processes, `(a confirmar)` until there is another independent one (**Evidence for each claim**).
- A line pointing to an outdated page: the correction, checked against the source the line
  cites (tracker, link), with the old text struck through and `supersedes:`.
- A decision **taken**: under `## Decisões` on the page, with the date, who decided and the
  source; if it is not in the tracker yet, the proposed `tracker_create_decision` and
  `tracker_decide` (`tracker.md`).
- A decision **only discussed**, or a line that does not say: never becomes a decision, in the
  wiki or in the tracker. It goes on the page as an open discussion, with the date.
- A request, promise, or action with an owner or deadline: the proposed
  `tracker_create_action` (a short title and a `context` that cites the draft as its origin),
  after checking the tracker does not have it. The person's own
  technical task does not go in.
- Nothing new, or already in the wiki or the tracker: "no destination", in one line.

Show one short proposal per line and ask for one approval for the wiki batch. The tracker is
always a **proposal**, approved item by item or as a block; never write to it directly. With
approval: the pages, `wiki/index.md` (new page or changed summary) and the approved tracker
operations (without the tracker, `## Para o tracker` in today's `wiki/daily/`). Then, always,
the log line, also when everything had no destination or was declined (a line presented and
answered counts as read; a file the person left for later stays out):
`## [AAAA-MM-DD] sessoes | raw/sessoes/2026-11-26.md (1-12), raw/sessoes/2026-11-27.md (1-6); N pages, N tracker proposals (N approved), N no destination`.
The file in `raw/sessoes/` stays as it is.

## What not to save

The brain is about the person's work. Sources bring in data about other people, and
the brain is not the place for it. This applies to every skill that writes to the brain
(ingest, sweep, morning, wrap-up, meeting and the rest), in wiki/ and in raw/:
- About third parties (colleagues, customers, family), never save data about children
  or dependents (including school and routine), health, religion, sex life, union
  membership, biometrics, racial or ethnic origin, political opinion or detailed personal
  finances.
- When such data shows up in a source, save only the work fact ("off on 12-11, family
  matter") or nothing. In raw/, replace the passage with `[omitido]` when you create the
  copy, instead of copying it.
- 1:1s, HR and pay: `sensitive: true`, never promoted to the Playbook, neutral title
  in the tracker.
- The person can ask at any time to remove something. Delete the file with `brain_push`
  (`delete: true`), raw/ included (the one exception to leaving raw/ alone), remove the
  references in other pages and note in wiki/log.md only that something was removed,
  without repeating the content. Tell them the brain's version history still keeps the
  earlier copy until the brain is deleted.

`wiki/me/connectors.md` has `title` and `visibility: private`. Use a table with columns
`connector`, `status`, `checked`, `exception`; one row per connector and category when
needed. Store only status metadata and the confirmed exception reason, never source
content, passwords or tokens. Setup-brain records the check; morning updates when
status changes. Read first, write with the head read and reread to verify, following
this page's sync route. Do not publish or promote this status to the Playbook
or tracker; admins never read personal brains. This page neither changes company
policy nor creates an administrative view.

## Evidence for each claim

In **topic or process** pages (`wiki/topics/`, `wiki/processes/`, including the Playbook),
each factual claim needs **two independent sources**: different conversations
or documents. Two messages in the same thread, even from different people, count as one
source. Copies, forwards, exports and summaries of the same original also count as one.
If independence is uncertain, retain that uncertainty. Cite sources alongside the claim;
the page’s `sources` list alone is not enough.

With one source, write **`(a confirmar)`** (“to confirm”) and keep the citation. Remove
the marker only when another independent source supports the same claim. Without a
source, do not write it as fact; list it for review. Inference stays `(inferido)`
(“inferred”), even with citations. **People and meeting** pages still need one source;
other page types retain their rules. Apply the two-source rule when copying a meeting
claim into a topic/process page.

Examples (alternatives for the same claim):

- Topic/process: `The batch runs weekly (a confirmar). [[raw/chat/thread-a]]`
- Confirmed topic/process: `The batch runs weekly. [[raw/chat/thread-a]] [[raw/drive/manual]]`
- Person: `Ana owns the pilot. [[raw/chat/responsaveis]]`
- Meeting: `The group agreed on a weekly batch. [[raw/meet/2026-11-02-piloto]]`

`/lint` lists topic/process claims with fewer than two independent sources, including
those already marked `(a confirmar)`, with page, passage, sources and what is missing.

## Page versions in search

Corrections to passages retain struck-through text and a `supersedes:` note in the body.
Only when replacing an entire page, preserve the files and write in the initial frontmatter:
`supersedes: wiki/processes/piloto-v1.md` in the new one or
`superseded_by: wiki/processes/piloto-v2.md` in the old one (preferably both).
A path relative to the same brain’s root, inline or block lists, and quoted wikilinks
are accepted. Prefer paths with `.md`. Replacement is not inferred automatically.

`brain_search` hides superseded pages by default, before counting/limiting results.
For history, use `include_superseded=true`; older results carry `superseded: true`,
including with `files_only=true`. The new page may be outside the prefix or not contain
the query. Chains hide earlier versions; broken links, self-references and cycle members
remain visible for review. Without this metadata, search behaves as before.
`brain_read` and `brain_list` still show authorized history. Body notes do not replace
an entire page. A page without metadata is hidden only if another page in the same
authorized brain explicitly replaces it. Do not invent a second source or promote
private or sensitive content to meet the count.

## With a folder on disk (Claude Code, Codex)

Read and write files directly. `CLAUDE.md` is the schema for any agent; the root `AGENTS.md`
only points to it, for agents that look for that name (Codex). A brain without `AGENTS.md` (created
before it): create it with one line telling to read `CLAUDE.md`, and include it in the backup. To restore on a new machine, use `brain_download_link`
and the `curl` command it returns. At the end of every skill that wrote files, back up:
`brain_status` for the `head`, then `brain_upload_link(message, base_head=<head read at the start>)`
and its `curl` command, from the brain root, one `-F` per changed file
(`-F 'delete=<caminho>'` to delete). If the server moved since the session began,
nothing is written: download again, merge and upload.

In `brain_search(brain="company")`, the Playbook is not a place to search for sensitive matters (HR, pay, health, personal life, 1:1s or offboarding). Eligible searches with no results produce weekly counts for admins; sensitive/flagged terms are discarded. Searches of other brains are never logged.
