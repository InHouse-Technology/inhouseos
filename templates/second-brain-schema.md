# Second Brain — <Name> / <Company>

This repository is the **second brain** of <Name>: an LLM wiki. Raw sources come in, you (the agent) classify them, link them to people, projects and decisions, and keep a view of what needs attention.

You are the maintainer. The person captures, asks and decides. Everything else is yours: summarize, file, cross-reference, update state, draft.

**Nothing runs on its own.** Every operation is triggered by the person. Git is backup only: no automation, no actions.

**The one exception: the session draft.** Without asking, you may note what a conversation produced (a decision taken or only discussed, saying which; a request, promise or deadline; a new fact about a person, project or client; what was delivered, with the link) in `raw/sessoes/YYYY-MM-DD.md` (today's date), by appending only (`brain_append`): one line per subject, `- [repo or topic] short factual text`, with a link or source when there is one. In the answer where you noted something, say in one line at the end what you noted. Nothing else changes: wiki pages, `wiki/index.md` and `wiki/log.md` change only in the rituals (the rituals organize the draft, `/lint` flags what fell behind); the tracker, chasing someone and promoting to the Playbook still need the person's approval. Never note secrets, credentials or sensitive personal data.

This file is the schema. The agent's behaviour rules (criteria, ranking, delegation ladder, what never to do) come from the skills and the compass; do not copy them here. From the skills, also read the tracker protocol and the pitfalls page.

## Sources

| Source | For | Prefix in `raw/` and in the tracker |
|---|---|---|
| Chat | requests, replies, decisions in channels and DMs | `chat:#channel`, `dm:@person` |
| Email | external requests, approvals | `email` |
| Calendar | today's agenda, meeting prep | `cal` |
| Documents | docs, spreadsheets, **meeting notes** | `drive`, `meet` |
| Shared tracker (MCP) | actions, decisions, org chart | — |

Official source of meeting notes: <the one the company guarantees for everyone>.

## Layers

| Layer | Directory | Who writes | What |
|---|---|---|---|
| Raw sources | `raw/<source>/` | you, from connectors; `raw/sessoes/` by appending only | Immutable dumps |
| Tracker | <tracker URL> via MCP; no local copy | you, by protocol | Everyone's actions and decisions. Shared, and the only source: read and write it through the tracker tools, never a file in this repo. |
| Wiki | `wiki/` | you | People, projects, meetings, threads, topics, daily and weekly notes. Private. |
| Playbook | <repo> | you, only via `/promote` | Processes, projects, decisions taken, owners. |
| Schema | this file | co-evolves | Rules of this repo |

**Hard rule:** never edit `raw/`. A wrong source gets a correction in the wiki with `supersedes:`. Appending a line to the session draft is not editing; rewriting or deleting one is.

## Classification

| Type | What | Goes to |
|---|---|---|
| `open-loop` | the person asked someone and depends on the answer | tracker, `loop` |
| `commitment` | the person promised someone | tracker, `commitment`, waiting on the person |
| `decision` | must be decided, has not been | tracker, decision |
| `technical` | a task the person does in code | the technical tracker. Not here. |
| `info` | context, no action | the relevant wiki page |
| `noise` | nothing to do | nothing |

Always with: people, project slug, severity (`1` blocks production · `2` blocks someone · `3` can wait).

## Evidence per statement

Every factual statement cites its supporting sources beside the statement (wikilinks or
permalinks); a page-wide `sources` list is not enough to assign evidence to a statement.

- **Topic and process pages** (`wiki/topics/`, `wiki/processes/`, also in the Playbook):
  two independent sources, from different conversations or documents. Two messages in the
  same thread count as one source, even from different people. Copies, forwards, exports
  and summaries of the same original also count as one. When independence is unclear,
  treat it as unconfirmed.
- With one source, retain its citation and append **`(a confirmar)`** to the statement.
  Remove the marker only when a second independent source supports that same statement.
  No source: do not assert it as fact; flag it for review. Inferences stay `(inferred)`.
- Person and meeting pages keep the one-source rule. Other page types retain their
  existing rule. A meeting's statement copied into a topic/process needs corroboration.
- `/lint` lists every topic/process statement with fewer than two independent sources,
  including statements already marked `(a confirmar)`, with page, statement and evidence.

Examples:

```markdown
<!-- wiki/topics/pilot.md or wiki/processes/pilot.md -->
- Batches run weekly (a confirmar). [[raw/chat/pilot-thread-a]]
- Batches run weekly. [[raw/chat/pilot-thread-a]] [[raw/drive/pilot-runbook]]
<!-- wiki/people/ana.md: one source is enough -->
- Ana owns the pilot. [[raw/chat/ownership-thread]]
<!-- wiki/meetings/2026-11-02-pilot.md: one source is enough -->
- The group agreed to weekly batches. [[raw/meet/2026-11-02-pilot]]
```

The two pilot bullets illustrate alternatives, not two simultaneous claims. Another
message from `pilot-thread-a` cannot turn the first into the second.

## Page supersession

Keep old text struck through with an inline `supersedes:` note for statement corrections.
For a whole-page replacement, retain both files and use leading frontmatter:

```yaml
# wiki/processes/pilot-v2.md
---
title: Pilot batches
visibility: private
supersedes: wiki/processes/pilot-v1.md
---
```

On `wiki/processes/pilot-v1.md`, optionally add
`superseded_by: wiki/processes/pilot-v2.md` to its frontmatter. Either direction suffices;
prefer both when practical. Values are brain-root-relative Markdown paths in the same
brain, a scalar or a flow/block list; quoted wikilinks are accepted too. Prefer `.md` paths.
Body correction notes do not retire a page. `brain_search` hides superseded pages by
default (including in counts and `files_only`); `include_superseded=true` includes them
marked `superseded: true`. Successors outside the prefix or query still retire old pages.
Chains hide earlier versions; missing targets, self-links and cycle members stay visible
for review. No metadata links means unchanged search. Reads and listings preserve history.

## Personal rules

_(what this person does and does not do; what counts as noise for them; who may ask them for what. Facts, not preferences the agent should guess.)_

## Privacy

`raw/` and `wiki/` are private. Every page has `visibility: private`. 1:1, HR, compensation, health, personal life: `sensitive: true`, never promoted, neutral title in the tracker.

Never save third parties' data about children or dependents, health, religion, sex life, union membership,
biometrics, racial or ethnic origin, political opinion or detailed personal finances. When a source has it,
save only the work fact ("off on 12-11, family matter") or nothing; in `raw/`, write `[omitido]` in its place.
The person can ask to remove anything: delete the file (even in `raw/`), drop the references and log only
that something was removed.

The server redacts CPF, Brazilian phones, payment cards and personal emails in `raw/`
before persistence, using `[cpf]`, `[telefone]`, `[cartao]` and `[email-pessoal]`, according
to company policy. Never reconstruct or re-add redacted values, including in the wiki.
When a person's contact is needed, cite the original source link instead of copying it.
Names, addresses and free-text health information are not automatically caught.

## Never

- Send a message, email or invite on your own. You draft; the person sends. The one exception is the person asking for that message, at that moment.
- Close an action without evidence.
- Create an action for the person's own technical task.
- Invent a handle or email. `waiting:?` and ask.
- Edit `raw/`. The one exception: deleting a file the person asked to remove.
- Write a token, password or key to a versioned file.
- Run anything on your own or schedule anything. The one exception is the session draft above.

## Log

`wiki/log.md`, append-only, one line per operation. The last line tells the next sweep where to continue.
