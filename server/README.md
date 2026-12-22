
# iho-server

The InHouseOS server: tracker, brains, compass, skills and the MCP endpoint in one process, with everything it keeps in one volume (`/data`). One instance per company.

Included: `/health`, `/mcp` with `iho_whoami`, the second-brain tools, the tracker, standalone login, snapshots, skills served over MCP, company/personal onboarding, a first screen in the chat (MCP Apps) and offboarding. Registered collaborators are legacy compatibility, disabled in the tool catalog by default; InHouseAgents is not offered. Installation: [`install.sh`](../install.sh) at the repository root puts it on a VM with public HTTPS ([operator guide](../docs/self-host.md), [agent contract](../AGENTS.md)).

## Brains

Each person's second brain is a bare git repository at `/data/repos/people/<email>.git`.
Every read goes through server authorization for the authenticated caller, before git or snapshot lookup.
Personal brains are owner-only: admins cannot read other people's brains. `brain` defaults to the caller's
own repo; an explicit `brain` selects a currently authorized repo (`people/<email>`, `agents/<id>` or
`company`). `brain_catalog` discovers only readable repos. Search stays within the
selected authorized brain; unreadable and nonexistent brains return the same error with no metadata,
titles, snippets or counts. Each page of `brain_pull` checks access again.

Access is simple: your second brain is yours alone; every member reads the Playbook; admins and
people with a write grant write it. The Playbook is `/data/repos/company.git`, readable by every
admitted, active member (registered, active agent collaborators included). There are no other shared
brains, groups or read grants.

`brain_grant(kind, subject)` and `brain_revoke(kind, subject)` are admin tools that say who else writes
the Playbook: `person` / email, or `company` / `*` (every member). `brain` is always `company` and
`access` always `write`. `brain_grants` lists them. They live in `iho.db`, survive restarts and are
checked on every request. Each actual change emits an `iho.audit` line identifying the admin and change.
Grants are additive: removing one does not negate another matching grant.

An admin provisions `company` with `brain_bootstrap(brain="company")` and publishes with
`brain_push(brain="company", message=..., files=...)`. A person with a write grant can promote into
`company` without being admin: `brain_grant(kind="person", subject="ana@example.com")`, or
`brain_grant(kind="company", subject="*")` for everyone. Writers use `brain_push(brain="company")` or
`brain_upload_link(brain="company", message=...)`;
`base_head` conflicts behave as on a personal brain and the link is checked again when used, so a revoked
grant stops an outstanding upload. A write grant never creates a brain (`brain_bootstrap` stays admin), changes the Compass,
org chart or company skills, or manages grants. It never applies to agents, deactivated
people or identities outside the company's admission rules. `os_set_compass` separately
permits active human admins, C-level members and eligible named editors.

**Leftovers from shared brains (LAB-265).** Instances set up earlier may still have `shared/<name>` brains,
access groups (`brain_group_members`), read grants or group grants. They grant nothing now and nothing
is deleted or dropped. At startup the server logs one warning listing them, including the members of any
group that had a write grant on `company`: an admin redoes those as person grants. `brain_grants` lists
the leftover grants under `inactive`, and `brain_revoke` removes them. Shared brains and group memberships
have no tool: an operator removes them by hand once the company has kept what it wants (see
[doctor](../docs/doctor.md#brain-access)). The doctor's `brain-access` check warns, with counts only, until
then. A company export still carries the shared brains' content.

What a write grant may change can be narrowed for the whole instance (admins are never limited, and a
person's own brain never is). `IHO_WRITE_GRANT_PATHS` is a comma list of globs on the path from the brain
root: `*` and `?` stay within one folder, `**/` spans folders (none included), `!glob` excludes. Empty (the
default) allows any path. `IHO_WRITE_GRANT_DELETES=false` refuses deletes. A refused path is
`400 forbidden_path`, a refused delete `400 forbidden_delete`, and the whole push or upload is refused with
nothing written. For example, a rule for Markdown in six folders and root pages, never `CLAUDE.md` or
`README.md`, nothing deleted:

```
IHO_WRITE_GRANT_PATHS=wiki/processes/**/*.md,wiki/policies/**/*.md,wiki/rituals/**/*.md,!wiki/policies/connectors.md,!wiki/policies/privacy-exit.md,*.md,!CLAUDE.md,!README.md
IHO_WRITE_GRANT_DELETES=false
```
`brain_append` and `brain_edit` still write only the caller's own brain. These APIs do not automate
promotion consent.

`brain_changes(since=None, brain=None)` says what changed since a commit you already have, with the same
access as `brain_read`: `{"repo", "head", "commits": [{"sha", "message", "author", "date"}], "files":
[{"path", "status": "added" | "modified" | "deleted"}], "truncated"}`. Files are the net change (added
then deleted is no change). Without `since` it answers only `{"repo", "head"}`. A `since` that is not a
hex commit of that brain is `400 unknown_commit`: read the head again or download the brain. Lists stop
at `IHO_MAX_LIST_ENTRIES`, with `truncated: true`.

Download links remain short-lived, single-use bearer capabilities bound to the identity that requested
them. Redemption checks that identity's current activity and grants, including paused agents and
deactivated owners; a link issued before revocation stops working. Keep a link private: possession
permits redemption under the requesting identity. Download responses use `Cache-Control: no-store`.
Already downloaded copies or content in an agent's context cannot be recalled.

Personal git transport is available at `https://<instance>/git/<email>.git`. Call
`brain_git_token(ttl_days=30)` through your authenticated MCP session, then use its token as
the Basic auth password (username is ignored):

```bash
git clone https://<instance>/git/you@example.com.git
# enter any username and the personal git token as the password
cd you@example.com
# edit, git add, git commit, then:
git push origin main
```

Run `brain_bootstrap` first. Store the token securely in your credential manager; avoid putting it
in URLs, shell history or shared logs. The token is returned once in the MCP result (visible to the client/model), stored only as a SHA-256 hash,
and expires after 1–90 days (30 by default), independently of the one-hour OAuth access token.
`brain_git_tokens` lists ids and expiry/revocation metadata; `brain_git_revoke(token_id=...)`
revokes one of your tokens. Tokens authenticate only git, never `/mcp` or other APIs.
Agents can issue tokens only for their own brain at `/git/<id>@agents.iho.git`.

Every discovery, clone/fetch and push request checks current `brain_access` authorization. A git
token covers only its own brain, even for admins and agent owners; company/shared and other
people's brains cannot be selected. Deactivation/offboarding permanently revokes the person's
and their owned agents' git tokens. Pausing an agent also permanently revokes its git tokens;
resuming requires issuing new git tokens. Already cloned copies cannot be recalled.

Push supports fast-forward updates to `main` only; tags, other branches, branch deletions, symlinks and
submodules are rejected. Incoming packs are received into a temporary bare repo. Every new commit
(including intermediate and merged commits) is validated before reachable objects are imported
and `main` is atomically updated against its previous head. Concurrent server writes cause a
conflict: fetch, reconcile and retry. Protected files (`raw/` and configured extra prefixes) must
already equal their sanitized UTF-8 text: unsafe pushes are rejected with instructions to use
server tools or sanitize first; history is never silently rewritten. Existing history is retained.
Commit metadata/messages and filenames are not redacted by git transport.

Limits use `IHO_MAX_UPLOAD_BYTES` for the HTTP body, incoming pack and total unique expanded
changed content, `IHO_MAX_FILE_BYTES` per changed file, and `IHO_MAX_FILES_PER_UPLOAD` changed
paths across the push. At most 200 new commits are accepted per push. Compressed HTTP request bodies
are refused. Audit lines record identity, operation and outcome, never credential values or file
content. Only Smart HTTP routes are exposed; do not provide filesystem/SSH access or another
Git endpoint that bypasses server authorization. Operator access remains outside this boundary,
as [privacy.md](../docs/customer/privacy.md) states.

| Tool | Does |
|---|---|
| `brain_status`, `brain_bootstrap` | state of your brain; create it from the template (`src/iho/brain_template`, whose `BRAIN.md` is `templates/second-brain-schema.md`; older brains have `CLAUDE.md` and `AGENTS.md`, read as a fallback) |
| `brain_upload_link`, `brain_download_link` | single-use links for backup and restore with `curl`, without file content passing through the conversation |
| `brain_changes` | commits and changed files since a commit, for an incremental sync |
| `brain_list`, `brain_read`, `brain_search` | `ls`, line reads and `grep` on the server, for chat and Cowork where there is no folder |
| `brain_me`, `brain_set_me` | one Markdown page with what the person set (settings, permissions per kind of action, style, ritual preferences), their own words, connectors, their page and the short memory; one validated change to `wiki/me/settings.json`, as a commit with its reason |
| `brain_append`, `brain_edit` | write a piece of a file without the model rewriting it |
| `brain_pull`, `brain_push` | whole files through the conversation, for small files |
| `brain_git_token`, `brain_git_tokens`, `brain_git_revoke` | issue, list and revoke your own git-only credentials |
| `brain_import_link`, `brain_import_preview`, `brain_import_apply` | bring an existing second brain into your own (setup-brain): upload, see what comes in, then write |

**Importing an existing second brain.** `brain_import_link` returns a single-use link (30 minutes,
`IHO_IMPORT_LINK_TTL_SECONDS`) that opens an upload page in a browser and also takes `curl`: a git
bundle (`git bundle create brain.bundle --all`), or a `.zip`/`.tar.gz` of the folder, where a
`.git/` folder brings the history and the folder's files are the final state. The upload is staged
per person under `<data>/imports/` for a day (`IHO_IMPORT_TTL_SECONDS`); only object files are
copied out of an uploaded `.git/` (never its config, hooks, refs or alternates), and a bundle is
fetched with `transfer.fsckObjects`. `brain_import_preview` shows what would be written, without
writing. `brain_import_apply` rewrites the history in one `fast-export`/`fast-import` pass: same
messages, authors and dates; protected paths sanitized in **every** commit (so hashes change and
unredacted content never reaches the server); commit messages sanitized; `.git`, `.env*`,
`.obsidian/`, `__pycache__`, symlinks, files over `IHO_MAX_FILE_BYTES`, binary files in protected
paths and the `exclude` prefixes left out of the whole history. A loose vault (no `wiki/`, `raw/`
or `BRAIN.md` / `CLAUDE.md` at the root) goes under `wiki/`. A last commit adds missing frontmatter to wiki
pages (`visibility: private`; `sensitive` untouched), lists unindexed pages in `wiki/index.md` and
appends to `wiki/log.md`. An empty brain takes the imported history as its base; an existing one
gets a merge commit with both parents, keeping its own version of conflicting files (template files
are replaced). Limits: `IHO_MAX_IMPORT_BYTES` (100 MB, upload and expanded archive),
`IHO_MAX_IMPORT_FILES` (5000) and `IHO_MAX_IMPORT_COMMITS` (5000). People only, into their own brain.

`brain_search` excludes superseded Markdown pages by default, before counts and limits.
Use `include_superseded=true` for history; superseded matches and `files_only` entries carry
`superseded: true`. Either `supersedes` on a replacement or `superseded_by` on an old page
in leading frontmatter is enough. Values are brain-root-relative paths (scalar or flow/block
list; quoted wikilinks accepted). Resolution stays within the authorized brain and precedes
query/prefix filtering. Missing targets, self-links and cycle members remain visible.
Without supersession links, search behaves as before. Reads/listings preserve history.
See [the schema](../templates/second-brain-schema.md#page-supersession) for examples.

Writes are built in a throwaway index and published with `git update-ref <branch> <new> <old>`: if another write got in first, nothing is written and the answer lists what changed.

Measured on a synthetic brain the size of a real one (215 files, 2.3 MB), in the container: upload of 200 files 0.18 s, `brain_list` 14 ms, a search over the whole brain 81 ms, 49 MB RAM.


## Redaction policy

Every server write under `raw/` must cross `sanitize(text, policy) -> Sanitized` before
`GitStore` accepts it. Append/edit process the complete resulting file; push (text or base64),
bootstrap and single-use uploads use the same boundary. Direct store calls with plain bytes
or strings for `raw/` fail with `sanitized_required`, before writing blobs. Deletes are allowed.
Python's immutable wrapper and runtime guard prevent accidental bypass; this is not isolation
from malicious Python code executing inside the process.

Default kinds: `cpf`, `telefone`, `cartao`, `email-pessoal`. CPF uses check digits, cards use
Luhn (13–19 digits), phones require a Brazilian DDD and 8/9 subscriber digits (optional +55).
CNPJ stays. Personal domains include gmail.com, googlemail.com, hotmail.com(.br), outlook.com(.br),
live.com, msn.com, yahoo.com(.br), icloud.com, me.com, uol.com.br, bol.com.br and terra.com.br.
Corporate emails stay. Replacements use `[cpf]`, `[telefone]`, `[cartao]`, `[email-pessoal]`.

One instance serves one company. Set `IHO_SANITIZER` to a JSON object in the environment
(or a quoted JSON value in `server/.env`), for example:

```dotenv
IHO_SANITIZER='{"enabled_kinds":["cpf","telefone","cartao","email-pessoal"],"extra_personal_domains":["proton.me"],"allowlisted_emails":["team@gmail.com"],"allowlisted_domains":["partner.example"],"other_path_prefixes":["wiki/meetings/"]}'
```

All fields are optional. `enabled_kinds` defaults to all four; `[]` disables replacements,
while retaining the typed boundary and text-only requirement in protected paths.
Domain/email lists default to empty and match case-insensitively, by exact email or domain
(no implicit subdomains). Allowlisting takes precedence over personal-domain detection.
`other_path_prefixes` defaults to `[]` (wiki pages off); each entry is a relative directory
prefix, matched on a directory boundary. `raw/` is always protected. Invalid kinds, unknown
options and unsafe prefixes fail configuration validation.

Protected files must be UTF-8 text without binary controls other than tab/CR/LF. Binary raw
uploads/pushes return `unsanitizable_file` and reject the whole batch; text sent as base64
is decoded and sanitized normally. Other paths retain binary support unless opted into the
policy. Responses include `sanitization` counts per kind, never matched values; counts on a
conflicting write describe the attempted content. Commit messages and upload-link messages
are sanitized too. Original file content and search queries are never included in audit
messages; log messages/exceptions use the full default sanitizer regardless of persistence
exceptions, and MCP DEBUG payloads are omitted.

Smart HTTP git pushes must already be sanitized in every new commit and are rejected otherwise;
they never rewrite history. This affects new writes, not historical commits or administrative snapshot imports, which
restore complete existing repositories. See [privacy limits](../docs/customer/privacy.md#know-the-limits-of-redaction).

## Skills

The rituals are served by the server itself, so the agent needs no plugin: `os_list_skills` lists them (name, what it does, when to use it) and `os_get_skill(name)` returns the step by step plus the support docs it references. The MCP `instructions` field says a ritual runs only when the person types its slash command or explicitly asks for it ("abre o pacote", `/sweep`...); a greeting alone ("bom dia", "good morning") starts nothing. The English daily brief is `/goodmorning`; `/morning` still resolves but is no longer listed (`legacy_aliases` in the frontmatter). Rituals the company writes in the Playbook are described as written by its admins. The `<!-- private -->` marker lines of the hosted edition are removed when a skill is served; the text between them stays.

Automatic notes need the person's yes. `/setup-brain` explains what would be noted on its own (session notes in `raw/sessoes/`, the short memory `wiki/memory.md` and the pages the rituals write: meeting pages and their `raw/meet/` copy, `wiki/daily/`, `wiki/weekly/`, `wiki/me/connectors.md` and the `wiki/log.md` lines) and asks; `brain_set_autosave(agree)` records the answer as `settings.autosave` in the person's own `wiki/me/settings.json` (through `brain_set_me`; a brain from before is read in `wiki/settings.json` until its first change), and `iho_whoami` and `brain_status` return it (`null`: never answered, which counts as no). Every ritual follows one rule (`skills/brain.md` → Automatic notes): with `true`, it writes and says what it wrote; otherwise it shows what it would write and writes only on a yes. With no answer in setup, the first brief after it asks once more, and then no ritual asks again.

While today's daily brief is unopened, only the steps of another ritual the person asked for (`fechar-pacote`, `sextou`, `reuniao`, `sweep`, through `os_get_skill` or `prompts/get`) end with a short note about it; no other tool result carries one, and the instructions no longer suggest the brief. Lookup takes the name, an alias or the slash command (`/abrir-pacote`, "abrir pacote").

**The daily package, prepared before the conversation** (`iho.daily_package`). On business days the server prepares, with no LLM, the part of the brief it already knows: overdue items, today's queue, what others owe the person, stalled decisions, the coming due dates, suggested plans, sessions in progress and the Compass. It runs at `IHO_DAILY_PACKAGE_HOUR` and then checks every `IHO_DAILY_PACKAGE_CHECKIN_HOURS` within `IHO_BUSINESS_HOURS`, in `IHO_COMPANY_TIMEZONE`, inside the server's periodic task (the one that expires idle actions), five minutes after a start at the earliest. It writes `wiki/daily/<date>-pacote.md` in the person's brain: each section carries the time it last changed, and a check-in rewrites only the sections that changed (no commit when none did); it never touches `## Fontes`, which the person's own scheduled routine fills through the `preparar-pacote` ritual, every connector they have, each with the time it was read or its failure. Only people who used InHouseOS in the last 7 days (any tool call, or a brief opened), with a brain, active and not deactivated, get one; never an agent. With autosave off nothing is written: the server keeps the counts and the note says the package is kept on the server. The first answer of the day, in any client, carries a note (same block and `_meta` as the brief reminder, `daily_package`) with the times it was prepared and last checked, the counts, and "may be out of date" when the last check is older than two check-in intervals. Once a day, only while the brief is unopened; never for an agent, never on the call that opens the brief, and never for 30 minutes after the routine fetched `preparar-pacote`. Nothing leaves the company: the package goes only to the person's own brain.

**What you can do, taught one tip at a time** (`iho.features`, catalog in `iho/catalog/features.yaml`). A versioned catalog lists what people can use (the brief, scheduling the package routine, the suggested plan on an action, `reuniao`, `sextou`, sessions, the Compass, `novo-projeto`, personal agents), each with the date it went live, a request to paste in the chat, and the signal that shows use from what the server already records: a ritual fetched (`os_get_skill` or `prompts/get`), a tool or a tool argument (`suggested_plan`), a brief opened, a folder in the brain. A record per person (`feature_tips`, plus `tips_since` and `tips_off_at` on `people`, added by the tracker's migration) keeps when each item was shown, where, and when it was used or declined. In the first 21 days, at most one tip every other business day, only of an item neither shown nor used, as a note on the first answer of the day (after the request, never before it nor instead of it) or as the brief's last line; afterwards, up to two on Friday afternoon, news first. Never for a scheduled routine, an agent, or within 30 minutes of `setup-brain`, `setup-os` or `sextou`; never on a holiday. `sextou` ends with a "To learn" section (`os_features(purpose="week")`); `os_features` answers "what else can I do?" and `os_tips` records "no more tips", "tips again" or "not now" for one item. The first brief and the end of `setup-brain` offer to schedule `preparar-pacote`, with the client-by-client guide in `agendar-pacote.md`. `tracker_adoption_weeks` adds `tips` (shown, used after shown, declined, turned off), hidden for small groups.

Claude Code keeps only the first 2048 characters of each server's instructions and drops the rest without a word, so the whole text stays at 2000 or less in the worst case (every skill in both editions, personal agents on, a long company name, which is shortened) and goes in order of priority: who we are, the second brain, rituals, approvals, the rest. Each ritual appears once there, by its names and one short phrase; the full `when` stays in `os_list_skills`. Rules that do not fit are described in the tool they apply to (`tracker_close_action` explains `expect_title_contains`, `brain_search` that matching is literal). `tests/test_instructions.py` holds the budget.

Every served skill also appears as an MCP prompt (`prompts/list`, `prompts/get`), under its Portuguese
and English names and aliases, with an optional `lang` (`pt` or `en`) argument. In Claude Code, use
`/mcp__<server>__<prompt>` (for example `/mcp__inhouseos__setup-os`); in claude.ai, select it from
the connector's prompts menu. Names and aliases resolve in either language regardless of the company setting.
Each prompt is a user message with the ritual, which runs because the person asked for it, with the same rendered text and
support documents as `os_get_skill`. Prompts use the same authenticated endpoint and access rules
as tools, including deactivation checks; selecting a prompt does not grant admin permissions.

`iho_whoami` reports `via: "iht"` when authentication used a verified iht instance assertion, plus
`door: "<verified issuer>/mcp"` (normally `https://inhouse.technology/mcp`). Other callers, including
registered agents, report `via: "direct"` without `door`. `server` always identifies the actual
instance. `setup-os` and `setup-brain`, through either tools or prompts, render the connector to add,
reconnect or distribute as `door` for iht callers and `server + "/mcp"` for direct callers. This is
per request, independent of the instance's configured auth mode; a local OAuth client named `iht`
does not select the door. The rendered `company.connector_url` exposes that same choice.

| Skill | Aliases | Does |
|---|---|---|
| `setup-os` | `configurar-empresa` | company onboarding, by an instance admin, Compass first |
| `setup-brain` | `setup`, `configurar-meu-brain` | personal brain, first sweep and daily package in chat |
| `morning` / `bomdia` | `daily-brief`, `open-package`, `abrir-pacote`, `bom-dia` | the morning package: agenda, the queue, offers, what arrived, chases, decisions, meetings to prepare and ingest |
| `prepare-package` / `preparar-pacote` | `complete-package`, `completar-pacote` | the person's own scheduled routine: reads every connector they have and fills `## Fontes` of the package the server prepared, each source with the time it was read or its failure; never writes anywhere else |
| `wrap-up` / `fechar-pacote` | `close-package`, `boanoite`, `boa-noite`, `fechar-o-dia` | the evening close: bumps sent, closes with evidence, outcomes of the day's suggestions, what is due tomorrow |
| `sweep` | `varredura` | approved sources since the last sweep, classified, with proposed actions and pages |
| `ingest` | `ingerir` | ingest one source after approval, record decisions, offer promotion and update people and projects |
| `lint` | `revisar-brain` | evidence, tracker health, wiki gaps, promotion and consistency; fixes require approval |
| `weekly` / `sextou` | `close-the-week`, `weekly-review`, `fechar-a-semana`, `resumo-da-semana` | the week's close: briefs, work done, project updates, meetings without a page, what slipped past the brief, next week |
| `meeting` / `reuniao` | `prepare-meeting`, `pre-read`, `preparar-reuniao`, `pre-leitura` | before: context and the organizer's pre-read; after: ingest the notes, one or a batch |
| `promote` / `promover` | `promote-to-company`, `share-with-company`, `promove`, `promover-para-empresa` | a process, project, decision or owner into the Playbook, with consent |
| `compass` | `direction`, `period-direction`, `direcao`, `direcao-do-periodo` | read the Compass; an admin publishes a new version |
| `new-project` / `novo-projeto` | `project-kickoff`, `open-project`, `kickoff`, `abrir-projeto` | the project in the tracker with its `kickoff`, open items linked; nothing in the Playbook |
| `project-update` / `atualizar-projeto` | `update-project`, `project-report`, `update-do-projeto`, `report-de-projetos` | the cycle update drafted for the owner; the project meeting report |
| `close-project` / `fechar-projeto` | `end-project`, `project-closing`, `encerrar-projeto`, `fechamento-do-projeto` | verdict, results, legacy and pending items in the project's `closing` in the tracker; processes it created go to the Playbook |
| `app-section` / `secao-de-app` | `app-in-brief`, `app-no-pacote` | a new InHouseCloud app's section of the daily brief, from its read tools: drafted, shown, saved by an admin after approval or sent to an admin through the tracker |

They are package data under `src/iho/skills/`: `<identity>/SKILL.md` with a small frontmatter (`name`, `description`, `when`, `aliases`, `docs`), and shared support docs at the root (`company.md`, `tracker.md`, `compass.md`, `brain.md`, `armadilhas.md`, `projetos.md`). English editions mirror that layout in `skills/en/`, using the same directory identities and support document filenames. They read the brain with the `brain_*` tools, the tracker with `tracker_*`, and chat, email and calendar through each person's own connectors. Company values are `{{placeholders}}` filled from `IHO_COMPANY_*` and company settings, never written in the text. The Playbook's `wiki/rituals/` pages are the company's editable suggestions; the steps come from the skills. Source reads first check workspace/account metadata against the configured account domains (`{{account_domains}}`), show the workspace and ask for approval; a mismatch or unverifiable domain blocks reads and import offers. See [source connectors](../docs/customer/second-brain.md#choose-what-the-assistant-reads).

### The company's own skills

A company keeps the skills that are only its own in the Playbook, under `skills/`, with no
server release and no plugin: `skills/<identity>/SKILL.md` with the same frontmatter (`name`,
`description`, `when`, `aliases`, `docs`) and shared docs at the root of `skills/`. A company
skill's `docs` may also name the server's support docs (`tracker.md`, `company.md`...), which come
in the request's language. `os_list_skills` and the MCP prompts list them next to the server's
skills with `source: "company"`; `os_get_skill` serves them with the same `{{placeholders}}`
filled. They are read at the current company head on every request, so a saved skill takes effect
without restarting. They are written in the company's own words: one edition, served as written
for either `lang`.

- **Only admins write `skills/`.** Everyone's agent runs these as instructions, so a write grant on
  the Playbook does not reach that folder (same rule as the Compass).
- **Never in silence.** A company skill never replaces a server skill: if its folder, name or any
  alias is already a server name or alias (in either language), or another company skill's, it is
  left out. A company doc named like a server doc is left out too.
- **An invalid skill does not break the catalog.** No frontmatter, missing `name`/`description`/`when`,
  non-UTF-8 text, a file over `IHO_MAX_READ_BYTES`, a folder name outside `[a-z0-9-]`, or a `docs`
  entry that does not exist: that skill stays out and the rest is served.
- **Admins see why.** For admins, `os_list_skills` adds `company_skill_warnings` (`path`, `code`,
  `message`): `name_conflict`, `doc_conflict`, `invalid_skill`, `invalid_text`, `invalid_name`,
  `too_large`, `missing_docs`, and `unknown_placeholder` (served, with the unknown `{{...}}` left
  as written), plus the section codes below. Setup-os step 6 checks it.

### Sections of the rituals' output

A company skill with `section_of: bomdia` (or `fechar-pacote`, the wrap-up of the day, or `sextou`,
the week) in its frontmatter is not a skill of its own: it is a section the company adds to that
ritual's output, so each company tunes its rituals with the tools it has, again with no release. Each
ritual has its own `after` anchors (`company.md` lists them; `fechar-pacote` defaults to `amanha`,
`sextou` to `proxima`), takes up to 8 sections, and returns them in `company_sections` the same way
as the brief below. Only the output is tuned: the ritual's flow stays the server's. `os_get_skill("bomdia")` (and the `bomdia` prompt) returns the
sections in `company_sections`, in brief order: `name`, `title`, `description`, `after` and
`after_title` (the brief section it follows, or `topo`; `order`, 0 to 99, sorts sections with the same `after`), `days` (`mon`..`sun`), `for` (`all`,
`leaders`, `area:<Area>`, `email:<address>`), `tools`, `text` and `path`. The body has the
headings Collect/Coletar and Present/Apresentar, and optionally Queue/Fila, Suggestions/Sugestões
and Write/Gravar: what to collect, how to show it, what goes into the person's queue, which
suggestions it makes (inside the brief's cap of five offers; the queue cap is ten) and what it writes to `wiki/daily/`. The
brief runs them after its own collection; a missing tool or an error shows one line and the
brief goes on. A section with `app: <slug>` belongs to that InHouseCloud app: its `tools` must be the
app's gateway tools (`<slug>__<tool>`), `company_sections` carries `app`, and the brief leaves it out,
without a line, for someone who has none of them in the session, since that person has no access to the app. When a new app goes on the air,
InHouseCloud's `ihapp_deploy_status` returns a draft (`brief_section`); the `secao-de-app` skill
adapts it, shows it and saves it only after approval: an admin writes `skills/<slug>/SKILL.md`, anyone
else sends it to an admin from `iho_whoami`'s `admins` with `tracker_create_action`. All of this is on only with
`IHO_APPS_IN_CONNECTOR=true` (off by default, since the connector serves no app tools today): off, `secao-de-app` is
not served even with iht sign-in, a section with `app:` stays out with `invalid_section`, and the text skills, docs,
tool descriptions and the instructions mark with `<!-- apps -->` ... `<!-- /apps -->` (`iho.agent_text`, like the
agents markers) goes out, so the model reads no word about InHouseCloud apps. Sections are not listed as skills (`os_list_skills` names them under the ritual)
and are not served alone. An invalid one stays out with a warning: `unsupported_ritual` (only
`bomdia`, `fechar-pacote` and `sextou` take sections), `invalid_section` (`days`, `for`, `after`, `tools`, `app` or the
body out of format) or `too_many_sections` (more than 8). Admins also get `company_skill_warnings` in
`os_get_skill("bomdia")`. A write to `skills/` is checked before it is committed: one that would leave
a section out for the cap (a ninth, or a new folder that sorts before the eighth) is refused with
`too_many_sections`, naming the sections there, and nothing is written; the warnings of the paths a
write leaves out for any other reason come back in its result as `company_skill_warnings`. The format is in `company.md` (Company skills and sections).

The company also hides sections of the server's default output, per ritual, in the Playbook's
`skills/rituals.json`: `{"sextou": {"hide": ["agentes", {"section": "saude", "for": "area:Operações",
"days": "sex"}]}}`, with the same anchor ids and the same `for`/`days` format. The ritual's
`os_get_skill` returns what is hidden in `hidden_sections` (`section`, `title`, `days`, `for`), and the
prompt lists it under `# hidden_sections`; the ritual leaves those sections out, with the collection
that only serves them, for whom and on the days they apply. The core never hides (domain check,
privacy, never sending, approval before writing to the tracker, the `wiki/log.md` line, the call that
counts the daily brief): trying it, naming a section that does not exist, or a malformed file stays
out with a warning in `company_skill_warnings` (`core_section`, `unknown_section`, `invalid_hide`,
`invalid_rituals`, `unsupported_ritual`), checked on write like the rest of `skills/`. Layers: the
server's default, then the company's sections and hidden ones, then each person's ritual preferences in their `BRAIN.md`.

Setup-os asks the company's language as its first question, once, suggesting the language of the
person's messages. After verifying human admin status, it saves `{"language":"pt"}` or
`{"language":"en"}` in the Playbook's `wiki/settings.json` with the existing guarded brain
writes, preserving other keys. Missing/invalid settings keep Portuguese. The current company head
is read on each request, so a saved choice takes effect without restarting. `os_list_skills(lang="en")`,
`os_get_skill(name="bomdia", lang="en")` and prompt `lang` arguments override the edition for one
request without changing company settings. Catalog names, descriptions, skill text and all returned
support docs follow that edition. Prompt descriptions follow the company language when listed and
the override when fetched. Both name sets always resolve. Claude responds in the person's language;
persisted brain paths, section titles, operation names and evidence markers stay consistent across editions.

The same company `wiki/settings.json` holds `connectors`: confirmed `status`, ISO `updated` date,
admin email `by`, `account_domains`, and `items` with `category` (`email|calendar|chat|documents|notes|other`),
`connector`, boolean `required`, activation `how`, `help`, and `exceptions` (`who`, `reason`).
Setup-os preserves other settings and saves this key and the human policy together with a guarded
write and read-back. `{{required_connectors}}` and `{{recommended_connectors}}` render validated
policy from the current head; absent/invalid policy says it is not defined yet and retains the
previous confirmed-list flow. Unknown fields have no effect. `{{connectors}}` remains the instance's
starting suggestion. For internal people, setup-brain cannot complete with a required connector missing without an
exception, including a mismatched/unverifiable workspace domain. Morning repeats one activation
line per missing required connector without blocking the brief, and is silent when requirements
are met. Status metadata lives only in the person's private `wiki/me/connectors.md`; admins gain
no status view. Recommended connectors never block.
`{{account_domains}}` renders validated plain lower-case domains from `connectors.account_domains`,
dropping invalid entries and duplicates; absent/invalid lists fall back to `{{domain}}`. Setup-os
asks the admin to confirm or edit a pre-fill from their authenticated email domain plus the proved
domain, excluding the public mail provider list centralized in `skillbook.py`. An authenticated
email domain outside the account domains makes the person external: requirements become
recommendations, setup and briefs do not nag, and their own accounts never import company sources.
Role/person exceptions still apply to internal people.

## Screens in the chat (MCP Apps)

Hosts that support MCP Apps (`io.modelcontextprotocol/ui`, spec 2026-01-26) render a screen inside the conversation. The server serves one page, `ui://iho/app.html` (`text/html;profile=mcp-app`, in `src/iho/ui/`), and the tools that use it point to it in `_meta.ui.resourceUri`. Hosts without MCP Apps get the same tools with a text answer.

| Tool | Visible to | Does |
|---|---|---|
| `os_show_queue` | model and screen | the person's queue (what waits on them, what they wait for); the screen refreshes itself every 30 s and can ask Claude to draft a chase |
| `os_request_approval` | model and screen | asks the person to approve a write before the agent does it; the screen shows Approve and Reject |
| `os_decide_approval` | screen only | answers the request |
| `os_approval_status` | model | pending, approved or rejected |

An approval can only be answered on its screen: `os_decide_approval` has `visibility: ["app"]`, so the host keeps it out of the model's tools, and it also needs a nonce that travels only in the result's `_meta`, never in the text or the structured content the model reads. A host that ignored visibility still could not let the model approve its own request. Approvals live in `/data/iho.db`, one person each.

Only a host that shows screens can answer an approval, so the server instructions depend on what the client declares at `initialize`. A client with `io.modelcontextprotocol/ui` (and `text/html;profile=mcp-app` among its `mimeTypes`, if it lists them) under `capabilities.extensions`, or under `experimental` for older hosts, is told to use `os_request_approval`. Any other client, such as Codex CLI or Claude Code, is told to show the exact write and wait for the person's own OK in the chat. The tool stays listed for both, because in stateless HTTP the tool list does not know who initialized.


## Offboarding

When someone leaves, an admin cuts their access at once. Without that, a person removed only at the login provider keeps working until their sign-in ends (`IHO_SESSION_DAYS`, 30 by default): the server asks the provider only at login.

| Tool | Who | Does |
|---|---|---|
| `person_deactivate` | admin | cuts the person's access (below); the result says how many grants and links were revoked and which agents were paused |
| `person_reactivate` | admin | lets them sign in again and marks them active in the tracker; lists the agents still paused so the admin resumes the right ones with `agent_resume` |
| `person_list_deactivated` | admin | who, since when, by whom, why |

`person_deactivate(email, reason?)` does, in one call and safe to repeat:
- **Records it** in the `deactivations` table of `iho.db`, so it survives restarts and applies in every auth mode, dev included (a deactivated dev user is refused).
- **Revokes every OAuth grant** of that e-mail (all its access and refresh tokens) and any unused authorization code. The next `/mcp` call with an old access token is a 401 and a refresh fails. The check also runs on every token load, so a token that slipped through still fails.
- **Refuses new logins** for that e-mail in the OAuth callback (`access_denied`, even for an invited e-mail), until `person_reactivate`.
- **Revokes personal git tokens**, including those of owned agents; reactivation does not restore them.
- **Kills their single-use brain links** (`brain_upload_link`, `brain_download_link`, `brain_import_link`) that were not used yet.
- **Pauses the agents they own** (an agent works for a person) and says which; while the owner is deactivated, `agent_resume` and `agent_register` for that owner are refused (`owner_deactivated`). Reactivating the person does not resume agents on its own: some may have been paused by hand.
- **Marks the person inactive in the tracker** (`Person.active = false`: out of adoption and the digest; items and history stay).

You cannot deactivate yourself (in dev mode that would lock out the only user), an agent (`agent_pause`) or a non-address.

**The private brain is deleted after 30 days.** Deactivation immediately takes the
repository out of service and reports `brain_delete_at`. Reactivation lets the person
sign in again and start a fresh brain. Company exports contain the Playbook.
While active, the person can export their own brain or promote individual non-sensitive
work items. A restore preserves local retirement records and skips retired private brains.

The primitive is `iho.offboarding.Offboarding.deactivate(email, by=..., reason=...)`; the tools are thin wrappers, so the iht gateway can call the same thing when it cuts access centrally. Not done: asking the upstream provider on refresh whether the account still exists. Instead every token is checked against today's `IHO_ALLOWED_DOMAINS` and `IHO_ALLOWED_EMAILS`, and a sign-in ends `IHO_SESSION_DAYS` after the login, refreshed or not; the person then signs in upstream again, which an account removed there cannot.

## Try it

For a laptop only, in a checkout that was never installed: this overwrites `server/.env`, which on an installed
server holds its secrets. To install, use `install.sh` ([docs/self-host.md](../docs/self-host.md)).

```bash
cd server
printf 'IHO_DEV_TOKEN=%s\nIHO_DEV_USER=you@example.com\n' "$(openssl rand -hex 24)" > .env
docker compose up --build
curl http://localhost:8080/health
```

Point an MCP client at `http://localhost:8080/mcp` with `Authorization: Bearer <IHO_DEV_TOKEN>`.

## Settings

All from `IHO_*` variables (or `server/.env`).

| Variable | Default | What |
|---|---|---|
| `IHO_DATA_DIR` | `/data` | `iho.db` and `repos/` live here |
| `IHO_PUBLIC_URL` | `http://localhost:8080` | the URL agents connect to |
| `IHO_AUTH_MODE` | `dev` | `dev` (one fixed token), `standalone` (own OAuth), or `iht` (only iht assertions and registered agent tokens); add iht login to dev/standalone with `IHO_IHT_ISSUER` |
| `IHO_OIDC_PROVIDER` | `google` | `google` (supported and tested), or `oidc` for any OpenID provider with discovery |
| `IHO_OIDC_ISSUER` | `https://accounts.google.com` | the OpenID provider's issuer URL; its `/.well-known/openid-configuration` must answer |
| `IHO_OIDC_CLIENT_ID`, `IHO_OIDC_CLIENT_SECRET` | | the OAuth client you create at the provider, with redirect URI `<IHO_PUBLIC_URL>/oauth/callback` |
| `IHO_OIDC_TRUST_MISSING_EMAIL_VERIFIED` | `false` | sign-in needs `email_verified: true` from the provider; `true` also accepts a provider that does not send the claim, only for a company directory whose admins set every address (an explicit `false` is always refused; Google always needs `true`) |
| `IHO_ALLOWED_DOMAINS` | | direct sign-in: verified e-mails of these domains (with Google, the Workspace domain must match too) |
| `IHO_ALLOWED_EMAILS` | | direct sign-in: invited people from other domains |
| `IHO_SESSION_DAYS` | `30` | a sign-in lasts at most this many days from the login, refreshed or not; then the person signs in with the provider again. `0`: no limit. Taking an address or domain out of the lists cuts its tokens at once, after the restart that applies it |
| `IHO_COMPANY_NAME` | | the company name the skills and the MCP instructions use |
| `IHO_COMPANY_DOMAIN` | first of `IHO_ALLOWED_DOMAINS` | the company's proved domain; fallback for connector account domains |
| `IHO_COMPANY_CONNECTORS` | `Slack,Gmail,Google Calendar,Google Drive` | connectors each person is expected to have on their agent; the skills check them, they do not install them |
| `IHO_COMPANY_MEETING_NOTES` | | the official source of meeting notes, e.g. `Gemini notes in Google Drive` |
| `IHO_RADAR_PLANS_URL` | | optional: HTTPS address of an external planning tool that the tracker appends a plan id to, e.g. `https://radar.example.com/planos/`; empty, plan ids show without a link |
| `IHO_DAILY_PACKAGE` | `true` | the daily package the server prepares before the conversation; `false`: nothing is prepared and no note goes out |
| `IHO_DAILY_PACKAGE_HOUR` | `6` | the hour of the day's first preparation |
| `IHO_DAILY_PACKAGE_CHECKIN_HOURS` | `2` | check-ins every this many hours (1 to 6) within the business hours |
| `IHO_BUSINESS_HOURS` | `08-18` | business hours of the check-ins, `HH-HH`, both included |
| `IHO_COMPANY_TIMEZONE` | `America/Sao_Paulo` | the company's IANA time zone for the package's hours |
| `IHO_BACKUP_DIR` | unset (off) | scheduled snapshots go here (in the image: `/backups`) |
| `IHO_BACKUP_EVERY_HOURS`, `IHO_BACKUP_KEEP` | `24`, `7` | how often, and how many to keep |
| `IHO_OAUTH_REDIRECT_HOSTS` | `claude.ai,claude.com,chatgpt.com,localhost,127.0.0.1` | agents allowed to register and receive login codes |
| `IHO_ADMIN_EMAILS` | `IHO_TRACKER_ADMIN_EMAILS` | who registers agents, reads their brains and deactivates people (`person_deactivate`) |
| `IHO_DEV_TOKEN` | | dev mode only: the one accepted bearer token, 24+ characters |
| `IHO_DEV_USER` | | dev mode only: the email that token stands for |
| `IHO_IHT_ISSUER` | empty (off) | required in iht mode; optional additional login in dev/standalone; HTTPS issuer URL without trailing slash |
| `IHO_APPS_IN_CONNECTOR` | `false` | InHouseCloud apps on the connector: the `secao-de-app` skill (also needs iht sign-in), company sections with `app:` and the text marked `<!-- apps -->`; turn on only where `<app>__<tool>` tools reach `/mcp` |
| `IHO_TRACKER_WEB` | `false` | the tracker's read-only screens in the browser, with the instance's own login or, in iht mode, iht's (see Tracker); not in dev mode |
| `IHO_TRACKER_WEB_SESSION_HOURS` | `12` | how long a browser stays signed in to those screens |
| `IHO_TRACKER_PUBLIC_BASE_URL` | empty (relative links); `IHO_PUBLIC_URL` with the screens on | base of the `url` links in tracker tool answers |
| `IHO_WRITE_GRANT_PATHS` | empty (any path) | globs a write grant may change in the Playbook (see Brains); `!glob` excludes |
| `IHO_WRITE_GRANT_DELETES` | `true` | `false`: write-grant holders never delete files |
| `IHO_GATEWAY_ISSUER` | empty (off) | trusted MCP gateway issuer; enables the REST provider door (see Behind your own MCP gateway). HTTPS, or HTTP on localhost |
| `IHO_GATEWAY_AUDIENCE` | empty | required with the issuer: the `aud` the gateway signs for this instance |
| `IHO_GATEWAY_SCOPE` | empty | required with the issuer: one scope the token's space-separated `scope` must contain |
| `IHO_GATEWAY_JWKS_URL` | `<issuer>/.well-known/jwks.json` | where the gateway's keys are; chosen only by configuration. HTTP allowed for a gateway on the same private network |
| `IHO_GATEWAY_ORG_READERS` | empty | `audience=scope` pairs, comma-separated: other apps behind the same gateway that may forward the actor token it signed for them, during that call, to read `org_chart` and nothing else |

Dev mode has one token and one person. Publish it on localhost only, as `compose.yaml` does.

## Tracker

The shared tracker of actions, decisions, projects and suggestions runs inside the same process on the same SQLite file (`/data/iho.db`). Its 28 `tracker_*` tools keep their names and contracts and are served from its own catalog (`iho.tracker.tools`). Left out: `tracker_snapshot_link` (only the old local views used it) and the old screens' trust in proxy headers.

**Screens in the browser (`IHO_TRACKER_WEB=true`, off by default).** The tracker's read-only screens: the board at `/`, an action at `/ol/N`, a decision at `/d/N`, projects at `/p` and `/p/<slug>`, the team view at `/team`, the usage view at `/usage` (week by week: daily-brief adoption and who did the done actions, the person, the assistant in the conversation or a personal agent; the caller sees themselves, a leader their team, C-level everyone), and what you can do at `/recursos` (the catalog for the caller, unused first, from `/api/features`). The old links `/a/N`, `/time` and `/uso` redirect. Their JavaScript reads the tracker's REST routes (`/api/actions`, `/api/decisions`, `/api/projects`, `/api/digest`, `/api/team/stuck`, `/api/usage`, `/api/people`, `/api/me`). Only `GET` and `HEAD` reach them, so nothing is written from the browser: changes go through the agent.

- **Sign-in.** Standalone: people sign in through the same login app as `/mcp` (`IHO_OIDC_*`, the same `/oauth/callback`) and the same admission rules, never a proxy header. iht mode (a company hosted by inhouse.technology): `/mcp` still takes only iht assertions, and the browser signs in at iht's own OpenID provider (`IHO_IHT_ISSUER`) with the login client iht made for this company (`IHO_OIDC_CLIENT_ID`, `IHO_OIDC_CLIENT_SECRET`), returning to `/oauth/callback`. iht answers only for the company's members, so membership decides, as on `/mcp`: the domain lists and Google's `hd` rule do not apply; an unverified e-mail, an agent and a deactivated person stay out. The installer takes `TRACKER_WEB=true` with `AUTH_PROVIDER=iht`, `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET_FILE`; iht writes them on each Update. The session is a random token in an HttpOnly cookie (`SameSite=Lax`, `Secure` on HTTPS), valid `IHO_TRACKER_WEB_SESSION_HOURS` (12). Only its hash is stored, and a deactivated person loses it on the next request. `/logout` ends it.
- **Visibility.** The tracker applies requester/responsible-person (and action creator), current project membership, confirmed direct-report leadership and decision visibility rules. Tracker admins and C-level members see everything. The separate team-blocker view can traverse the management tree; see [tracker protocol](../docs/customer/tracker.md#know-who-can-see-an-item).
- **One host.** The cookie and the callback live on `IHO_PUBLIC_URL`. A request that reaches the server under another name (an old tracker hostname pointed here) is redirected to `IHO_PUBLIC_URL` with the same path. Alternatively, keep the old name elsewhere and redirect at the edge.
- **Links.** With the screens on, tool answers carry absolute links (`url`) to `IHO_TRACKER_PUBLIC_BASE_URL`, or to `IHO_PUBLIC_URL` when it is empty.
- **The home page.** `/` becomes the board; the connector instructions are no longer shown there.
- **Handing out the link.** `iho_whoami` returns the board's address as `tracker_board`, and `/setup-brain` ends by giving it to the person (`{{tracker_board}}` in skills; `nenhum`/`none` while the screens are off).

**Brains in the browser (`/b`, on with the screens).** Read-only pages of two brains only: the Playbook at `/b/company/` and the signed-in person's own second brain at `/b/me/`. `/b` opens the Playbook. The tabs read "Playbook" and "Meu brain", and page titles end in the same name. The URL never names a repository: `me` is taken from the session, and there is no address for another person's second brain or an agent's brain, admins included. Each request also runs the same check as `brain_read` (`Brains.browse_files`). The Playbook shows its Markdown wherever it lives (the iho layout in `wiki/` and older folders at the root); your own brain shows only `wiki/`. `raw/` and hidden files never show, and a link into `raw/` renders as the word "fonte" (or its label) without the source's path. URLs are relative to what the brain shows: `/b/company/wiki/processes/x.md`, `/b/me/projects/x.md`. Pages are Markdown rendered on the server (`markdown-it-py`, raw HTML off) with frontmatter as a small table, `[[wikilinks]]` and relative links resolved to pages of the same brain (unknown targets shown as text, other schemes dropped), and a "Citada em" list of the pages that link here. On the left, a folder tree with everything the brain shows (folders first, open on the way to the current page, which is marked; no script needed, `brain.js` only scrolls the tree to it); on a phone it goes below the page. A folder lists its subfolders and pages, with its `index.md` on top. `?q=` searches what the brain shows with the same literal search as `brain_search`, superseded pages left out. Same session, CSP and one-host rule as the tracker's screens; nothing is written from the browser. Code: `iho/brain_web.py`.

**The graph (`?grafo=1` on any `/b` address).** The links between the pages a brain shows, drawn as a graph, for the Playbook and your own (the same two brains, never `raw/`). On a page it is the local graph: the page and the pages one link away, or two with `&niveis=2`; on a folder or the root it is the whole brain, where pages without links are counted, not drawn. Links count both ways (wikilinks and relative Markdown links, as in "Citada em"). The way in is the toggle on top of the folder tree: "Página | Grafo" on a page (its local graph), "Pastas | Grafo" on a folder or the root (the whole brain); on a phone, where the tree goes below the page, the same toggle also sits on top of the page. The server sends the nodes and links as JSON inside the page (`<script type="application/json">`, `<` and `>` escaped); `brain-graph.js`, served from `/ui/`, lays them out with a force layout (no library), draws SVG, and handles zoom, pan and hover. Nodes are colored by top folder (`wiki/<folder>` in a Playbook's `wiki/`), the same color in every view, and sized by links; labels show for the focus and its neighbors, the best-linked pages, and every page once 40 or fewer are in view. At most 600 nodes (the best-linked) are drawn. Without script, the page lists the pages as links.

**The Compass in the browser (`/compass`, on with the screens).** The Playbook's `wiki/compass.md` as a screen, with the same access as `/b/company/`. A top strip shows `version`, how long `period_end` still holds (or that it expired), `owner`, `maintainer` and `updated`, with a link to the file. The direction table (columns Peso/Weight, Projeto/Project, Slug, Dono/Owner, Por que agora/Why now, matched by header in Portuguese or English) becomes three columns, weight 3, 2 and 1, with one card per project: owner, why now, its state in the tracker as a tag (Concluído when the project is `done` or its last update's farol is `done`; Pausado; otherwise the last farol: No prazo, Em risco, Travado; Sem update; Fora do tracker when the slug is not a tracker project), and the slug linking to `/p/<slug>` when that project exists. Finished projects go last in their column, faded, and the column header counts them. The tags come from the same project list every signed-in person already reads (`GET /api/projects`); if the tracker cannot be read, the cards show without them. Rows without a project are skipped. The rest of the document (intro, what left the direction, history, the constitution when it is in the same file) is rendered below without the table and without repeating the title. Without such a table, the whole document is shown. The tracker's menu links to it, and the file's own page in `/b` points to it. Read only: the Compass changes through `/compass` in Claude.

Who manages whom in the tracker comes only from the Playbook's org chart (`wiki/org.md`, parsed by `iho/org_chart.py`). Each person writes their own row with `org_set_me` (title, area, manager); a named manager counts only after confirming it with `org_confirm_report` (`org_pending` lists what waits), or when an admin writes the row. A confirmed manager sees their direct reports' items and the team view; `c_level: sim`, written only by an admin, sees everything and may publish the Compass. `org_chart` reads the whole table for any active member (confirmed managers only, deactivated people left out), and `iho_whoami` gives the caller's confirmed manager, direct reports and roles, so a gateway can pass them on to other apps. Gateway token `roles`/`reports` and the `X-Acting-*` headers are accepted and ignored. A write grant on the Playbook cannot change `wiki/org.md`. Without the table, org-derived direct-report and C-level visibility is absent; own-item and project-membership rules still apply, and `IHO_TRACKER_ADMIN_EMAILS` sees everything. Tables are created on start; schema changes after the first release will need SQLite migrations.

## Snapshots, export and import

A snapshot is one `iho-snapshot/2` `.tar.gz` with the instance core: `iho.db` copied with SQLite's online backup API (consistent while the server runs), one git bundle per brain with every ref, and a manifest. It is both the backup and the data format for moving an instance. See [restore or move an instance](../docs/self-host.md#restore-or-move-an-instance).


```bash
# on the source, while it runs
docker exec iho iho export /backups/move.tar.gz

# on the destination, from the checkout root, with the snapshot copied into its backup folder
docker stop iho
docker run --rm --volumes-from iho \
  --env-file <(sed -E "s/^([A-Za-z_][A-Za-z0-9_]*)='(.*)'\$/\1=\2/" server/.env) \
  "$(docker inspect -f '{{.Config.Image}}' iho)" \
  iho import /backups/move.tar.gz
docker start iho
```

`server/.env` quotes each value (`KEY='value'`), which Docker Compose reads as intended but `docker run --env-file` would pass on with the quotes, so the `sed` drops them; run it in bash or zsh.

The import runs in a one-off container with the installed container's image, settings and volumes, so it writes
to the same data the server reads. The installer tags the image it builds by release (`iho-server:<tag>`), so a
bare `iho-server` means `iho-server:latest`, which is not on the machine; Docker would try to pull it from a
registry.

The importer accepts snapshot v1 and v2. Snapshots from before Company Memory was removed may
carry its journal under `memory/` and a `memory` manifest entry; import skips both with a
warning and restores the rest.

Import goes into a stopped instance; it refuses a data dir that already has data unless `--force`, which moves the current data aside instead of deleting it. With `IHO_BACKUP_DIR` set, the server writes a snapshot on start and every `IHO_BACKUP_EVERY_HOURS`, keeps the newest `IHO_BACKUP_KEEP`, and reports the last one in `/health` (`backup.ok`, or the error). `iho backup-now` takes one on demand. Copying snapshots off the machine is your tool's job (rclone, restic, a NAS sync): the folder is the boundary, so the server holds no cloud credentials. A host folder mounted on `/backups` must be writable by uid 10001.

## Standalone login

The server is the OAuth server agents connect to: the MCP SDK serves `/register` (dynamic client registration, which claude.ai needs), `/authorize`, `/token`, `/revoke` and the metadata, and `iho.oauth` stores clients, codes and tokens in `/data/iho.db` (only hashes of tokens). `/authorize` sends the person to the sign-in provider; `/oauth/callback` admits a verified e-mail from an allowed domain or an invited one and hands the agent a code whose subject is that e-mail. Access tokens last an hour, refresh tokens 30 days; a refresh rotates both, and revoking either drops the whole login.

Registration is open, but only redirects to the hosts in `IHO_OAUTH_REDIRECT_HOSTS` are accepted, so another site cannot register itself and collect sign-ins. Cutting access when someone leaves is `person_deactivate` (see Offboarding); the callback refuses deactivated e-mails and every token load checks them. Not done: re-checking the upstream provider on refresh. Revocation through the SDK needs an empty `client_secret` field even from public clients.


## Behind your own MCP gateway


Set `IHO_GATEWAY_ISSUER`,
`IHO_GATEWAY_AUDIENCE` and `IHO_GATEWAY_SCOPE`. With an empty issuer (the default) nothing is mounted.
The door adds separate routes and never changes `/mcp`: hosted behind inhouse.technology (iht mode),
standalone login and dev keep working exactly as before, and the door works next to any of them.
`/health` reports `gateway: true|false`.

The gateway calls, with its RS256 actor JWT as `Authorization: Bearer`:

| Route | Answer |
|---|---|
| `GET /api/internal/mcp/v1/tools` | `{"schema_version": "1", "tools": [...]}`: the same tools as `/mcp` `tools/list`, with `_meta`, `annotations` and `outputSchema`, plus `access: read|write` from `readOnlyHint` |
| `POST /api/internal/mcp/v1/tools/{name}/execute` | `{"arguments": {...}}` → the `CallToolResult` JSON (`content`, `structuredContent`, `_meta`, `isError`), plus `result`: the structured answer |
| `GET /api/internal/mcp/v1/resources` | `{"resources": [...]}` (MCP Apps screens) |
| `GET /api/internal/mcp/v1/resources/read?uri=` | `{"contents": [...]}` |

Errors are `{"error": {"code", "message"}}`: 401 for a missing or bad token, 403 `person_refused` for a
valid token of someone this instance does not admit, and a tool's own 400/403/404 (another tool error
status becomes 400). Arguments are checked against the tool's input schema before it runs.

**The token, gateway-neutral.** RS256 with a `kid` found in the configured JWKS (cached five minutes,
one refetch for an unknown kid; a token never picks the URL). Required: `iss` (exactly the issuer),
`aud` (exactly the audience), `sub` (an e-mail), `scope` (contains the configured scope), `jti`, `iat`,
`nbf`, `exp`, with a lifetime of at most 300 seconds and 30 seconds of leeway. Client claims differ by
gateway and are accepted, never required: a plain MCP gateway may send `client`,
`oauth_client_id` and `request_id`; InHouseCloud's gateway sends `client_id` (may be null), `request_id`,
`email` (when present it must equal `sub`) and `groups`.

**Who gets in.** The same rules as a direct login, in every auth mode, iht included (the gateway is not
iht, so nobody else checked membership): `IHO_ALLOWED_DOMAINS` / `IHO_ALLOWED_EMAILS`, never an
`@agents.iho` identity, never a deactivated person (checked on every call). Admin rights still come from
`IHO_ADMIN_EMAILS`. The door puts the person in the same auth context `/mcp` uses, so every tool resolves
them with `current_actor()` unchanged; `iho_whoami` says `via: "gateway"`. Agent tokens and `/mcp`
tokens never work on the door, and gateway tokens never work on `/mcp`.

The gateway must reach `/api/internal/mcp/` with its bearer token: that path has to bypass any SSO
proxy in front of the host.

**A plain MCP gateway.** Register iho as a provider whose catalog path is
`/api/internal/mcp/v1/tools` and execute path `/api/internal/mcp/v1/tools/{tool_name}/execute`; it reads
the MCP shapes and the resource routes as they are.


## Auth, in one place

Every tool asks `iho.actor.current_actor()` who is calling. The auth mode only picks the `TokenVerifier` that turns a bearer token into that person, so adding a login mode never touches a tool.

## Tests

```bash
cd server
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest -q
```

## Company and personal onboarding

`os_get_skill("setup-os")` verifies the company and admin, explains privacy, confirms
the Compass, the admin's title and manager and company connectors, then starts personal setup.
`os_get_skill("setup-brain")` introduces the private brain, verifies access in the background,
creates or imports the brain, runs the approved sweep and opens the first brief in this chat.
It then offers the complete shortcut pack. Missing applicable required connectors without an exception keep onboarding
pending; morning repeats activation help without blocking the brief. Both use MCP only,
including claude.ai without a terminal.

`os_get_compass()` reads `wiki/compass.md` in `company`; `os_set_compass(text, base_head)` publishes it as an active human admin, active human C-level member or eligible active member named in the published Compass, with a required concurrency guard.
The read returns the full Compass (writes are capped at max_read_bytes). Other company pages use the
existing tools: creating the Playbook is admin-only; ordinary `brain_push` publication also permits authorized active human write-grant holders, subject to path restrictions. The served `company.md` defines
the shared paths read by every ritual. The confirmed company org chart populates the tracker's hierarchy cache on tool calls and
determines direct-report and C-level visibility. A pending reporting line grants no manager access. Privacy/exit policies are
documents, not automatic deletion/transfer jobs. SkillBook serves Portuguese or English from the
Playbook's `language` setting, with a per-request `lang` override; Claude replies in the user's language.

