# Playbook: reading and writing contract

The Playbook is how the company works: processes, policies, org chart, rituals and who owns
what. The whole team reads it; only people with write access change it. It lives in the `company` brain.
It answers "what is the rule today?". Decisions and projects do not live here (see **Decisions
and projects** below).

Specific playbooks the company may have (e.g. "B2B Playbook") are chapters of the Playbook;
"the Playbook" alone always means the company one.

## Check the connector’s company before reading

Before reading any people or content through a connector, including directories,
profiles, searches, access probes, channel discovery and notes, call `iho_whoami` to
check the instance. The company's proved domain is **{{domain}}**, from `company.domain`
in the settings returned by `os_get_skill`. Company accounts live on the domains
**{{account_domains}}**, from `connectors.account_domains` in `wiki/settings.json`;
without a valid list, the target is the proved domain. `iho_whoami.domain` is the person’s domain;
use the authenticated email domain to classify them, never to replace the target.
A person whose domain is outside this list is external: required connectors become
recommendations, never block setup or produce brief reminders. Never import company
sources through an external person's own accounts, even with an accepted workspace domain.

Use only account/workspace metadata to identify the connector: workspace/tenant name
and ID, connected account and verified corporate domain. Do not read directories,
profiles, messages or documents to discover which company it belongs to. A similar
name, a Slack slug, the person’s email or an available connector does not prove affiliation.

Compare the verified workspace/account domain with {{account_domains}}, case-insensitively,
using exact equality; do not assume suffixes or subdomains are acceptable. Show the
person which workspace/account and domain you see and which company account domains
you expect, before offering any read or import. A match to any domain in the list suffices.

- **Matching domain:** explicitly ask permission to read/import from that workspace,
  stating the sources, fields and time window. Wait for approval before the first read;
  importing is never automatic, even when the person requested setup. You may group
  verified connectors in one question with explicit scope. Approval to read does not
  approve publication: show the result before saving people in the Playbook.
- **Different domain:** the InHouseOS rituals do not import from it, read people or content
  there, or copy its data into a brain or the tracker; this is how this server's rituals work,
  not a limit on the person's other connectors. Explain the
  mismatch and ask them to connect the correct company account, or build the org
  chart manually from professional information they provide.
- **Missing or unverifiable domain**, for either the company or connector: mark it
  pending, do not offer an import and do not read content. Ask the admin to check the
  settings or connect a verifiable account; do not invent a metadata tool.

Repeat the check and permission question in every ritual before collecting, and whenever
the account/workspace or scope changes. Earlier approval does not authorize another
company. This rule applies to setup-os, setup-brain, sweep, goodmorning (bomdia), wrap-up
(fechar-pacote), ingest and any source checks during lint. Report blocked sources as missing coverage.

## Shared policies and pages

The skills’ language lives in `wiki/settings.json` in the Playbook: `language`
is `pt` or `en`. It is set when the company’s server is created. Without a valid setting, the
edition is Portuguese. `os_get_skill`, `os_list_skills` and prompts accept
`lang` to override the edition for that call alone. Names and aliases in both languages
work regardless of the edition. Respond in the person’s language.

In the same `wiki/settings.json`, `connectors` holds confirmed policy: `status:
confirmado`, `updated` (`YYYY-MM-DD`), `by` (the admin's authenticated email),
`account_domains` (a deduplicated list of plain lower-case domain names) and `items`.
Invalid `account_domains` entries are dropped; without valid entries, use the proved
domain, independently of the validity of the policy items.
Each item has `category` (`email`, `calendar`, `chat`, `documents`, `notes`, `other`),
`connector`, boolean `required`, `how`, `help` and `exceptions` (a list of `who` and
`reason`, empty without exceptions). Preserve `language` and other keys. Setup-os
saves this key and `wiki/policies/connectors.md` together, from the same approved
answers, with the head read, then rereads both. The human page separates required
and recommended connectors. Unknown fields do not define rules; invalid or missing
structure keeps the previous flow through the confirmed human list, without inventing
requirements. Ask the admin to define policy through setup-os.

Required: {{required_connectors}}
Recommended: {{recommended_connectors}}
For internal people, apply explicit exceptions by authenticated email or a role confirmed
in `wiki/org.md`; do not infer a role from an area or invent exemptions. A missing
role or ambiguous exception needs confirmation from the admin, without changing policy.
A required connector counts as connected only if available with a verified domain in
the account domains, following the check above; another company's workspace or unverifiable domain counts
as missing. Check metadata only, never content to test. Recommended connectors do not block.
For internal people, setup-brain does not complete with a missing required connector without an exception;
setup-brain explains once how to connect it. The rituals that read sources name what they could not read in one short line at the top (“Not read today: Gmail”), without repeating how to connect it, which they answer when the person asks why a section is empty. Status stays only in
`wiki/me/connectors.md` in their own brain, following `brain.md`; for external people,
record `excepted` with an external-person reason, without changing policy. Admins never
read personal brains and gain no status view.
Paths, keys, markers and brain section titles quoted literally in the skills are
persisted formats: preserve them in both languages so history and pending operations
can be resumed without incompatible copies.

All active members read the Playbook through `brain_list`, `brain_read` and
`brain_search`, always with `brain="company"`. Only instance admins write; no other role (owner of the company’s
Claude or hosting account) replaces that authorization. `iho_whoami` reports `admin`.
Publishing the Compass through `os_set_compass` also allows an active human C-level member or
one named in `editors:` of the already published Compass. `iho_whoami` reports `compass_editor`
before the interview. Anyone else runs the interview and hands the finished text to an admin,
C-level or editor. Only someone who can already publish can edit the YAML email list `editors:` in the front matter.

The Playbook is not a place to search for sensitive matters: HR,
pay/compensation, health, personal life, 1:1s or offboarding. Do not run these searches.
Eligible company searches with no results produce weekly counts of terms and safe
filters, without identity or exact timestamps, visible only to admins through `search_gaps`.
Sensitive terms or terms flagged by the sanitizer are discarded entirely; searches of
personal<!-- agents --> and agent<!-- /agents --> brains are never included. Default retention: 183
days. The operator can disable this with `IHO_SEARCH_LOG_ENABLED=false` and a restart.

`brain_bootstrap(brain="company")` creates initial suggestions only if the brain
is empty. It is safe to repeat; it does not restore or overwrite existing files.
For older installations with only an index, propose missing pages before creating
them through `brain_push`. Do not reinitialize the instance.

| Playbook path | Contract |
|---|---|
| wiki/index.md | index of shared pages |
| wiki/settings.json | company settings: language (`pt` or `en`) and connectors policy; preserve other keys |
| wiki/compass.md | direction and rules published through os_set_compass |
| wiki/org.md | table of email, name, title, area, manager_email, manager_status, c_level; each person writes their own row with `org_set_me`; a manager counts with `manager_status` blank or `confirmado`, never `pendente`; `c_level` (`sim`) and other people's rows, admins only |
| wiki/policies/connectors.md | category, connector, required or recommended, activation instructions, who helps and exceptions with reasons |
| wiki/policies/privacy-exit.md | personal brain privacy and deletion 30 days after deactivation |
| wiki/rituals/ | pacote-do-dia.md, fechamento.md, semana.md, preparacao-de-reuniao.md |
| wiki/processes/, wiki/policies/ | approved processes and policies, with owner and source; the rules in force live in the page's `## Regras` section |
| skills/ | the company's own skills and brief sections (below); only admins write |

Read policies and the org chart here, including during sweep and the daily brief.
`status: sugestao` is a proposal, not a decision: setup-brain needs the confirmed
connector list. The {{connectors}} setting is only a starting point when no policy
exists; it does not replace a confirmed list. Do not copy one person’s connector
status into company policy. The org chart is the source of who manages whom in the
tracker: a confirmed manager sees the team and their reports' items; `c_level` sees
everything and may publish the Compass; token claims do not count. Each person changes only
their own row, with `org_set_me`, and the manager confirms with `org_confirm_report`; never
edit someone else's row with brain_push unless you are an admin.

To save pages: read the file and current head; `brain_push(brain="company",
files=[{path: "wiki/...", content: "..."}], message="...", base_head=<head read>)`.
Publish only the approved text. On `conflict: true`, reread and reconcile; never
retry without base_head. Read back to verify. Do not delete pages during setup.
For Compass, use os_get_compass / os_set_compass rather than inventing another copy.

A page that no longer applies: if it has a replacement, keep both and link them with
`superseded_by` / `supersedes` (`brain.md` → Page versions in search); search hides the old
one. If it has none, delete it with `brain_push` (`delete: true`), only when the page owner,
C-level or an admin asks. First remove the links that point to it and its index entry; in
`wiki/log.md`, note what left, why and the head where it still exists. Version history
keeps the copy. A whole folder leaves the same way, page by page.

Personal brain privacy is enforced by server authorization, not an agent filter.
Admins cannot read personal brains. Disk/backup operators have technical access:
the promise never to read is also organizational policy, not end-to-end encryption.
The service deletes the private brain 30 days after deactivation. Only the person may export their own brain or share individual non-sensitive work items while they have access.

## Decisions and projects

Everything in its place, so whoever reads a process sees today's rule without digging through
dated decisions:

| What | Where |
|---|---|
| The decision as a record: who decided, when, the why and the options (`context`), open → decided, outcome, visibility | tracker (`tracker_create_decision`, `tracker_decide`, `tracker_list_decisions`) |
| The **rule** that came out of a decision | Playbook, in the `## Regras` section of the process or policy page it belongs to, with the `D-NNNN` as the why and the since when. If the rule changes, the line changes; git keeps the history |
| A decision that sets the direction for the period (focus, goal, what stays out) | Compass; only those who publish the Compass write it (`/compass`). The agent suggests, never writes it on its own |
| A temporary decision, or one valid only inside a project | tracker, with `project=<slug>` when it belongs to a project |
| Project: kickoff, people, dates, updates and closing | tracker (the project’s `kickoff` and `closing` fields, through `/new-project` and `/close-project`) |
| A process a project created | Playbook, `wiki/processes/`, like any process |

**Old folders.** Older Playbooks may have `wiki/decisions/` and `wiki/projects/`, or the
folders the Playbook's `CLAUDE.md` declares for decisions and projects (such as `decisoes/` and
`projetos/`). They are a historical archive, read-only: read them for context (an old decision,
an old project's kickoff) and cite the path, but never write a new page there or edit the ones
already there, even if the Playbook's `CLAUDE.md` says otherwise. The rule in force today goes
to the process or the policy; the project, to the tracker. An old project's `kickoff_ref` may
point to one of these pages: it is only a link.

## Company skills and sections

The company keeps its own skills in `skills/<name>/SKILL.md` of the Playbook, with
frontmatter `name`, `description`, `when` and, optionally, `aliases` and `docs` (support
documents at the root of `skills/`). Only admins write `skills/`. They are read on every
request, with no release, and never replace a server skill: a repeated name, an invalid file
or a missing doc stays out and shows to admins in `company_skill_warnings` (`os_list_skills`).

A skill with `section_of: <ritual>` is not a skill of its own: it is a **section** the company
adds to the output of a server ritual, with the tools it has. `bomdia` (the daily brief),
`fechar-pacote` (the wrap-up of the day) and `sextou` (the week) take sections. The ritual's
`os_get_skill` returns them in `company_sections`, in the order they appear. Only the output
is tuned: the ritual's flow (prepare, collect, classify, write, the tracker and brain rules)
stays the server's. Section frontmatter:

| Key | Required | What it says |
|---|---|---|
| name, description | yes | identity and one line on what the section shows |
| section_of | yes | the ritual: `bomdia`, `fechar-pacote` or `sextou` (any of their names or aliases) |
| title | no | the heading in the output; without it, the `name` |
| days | no | when it runs: `mon` to `sun` (or `seg` to `dom`), `weekdays`, `all`; without it, every day |
| for | no | for whom: `all`; `leaders` (someone has the person's email as a confirmed `manager_email` in `wiki/org.md`); `area:<Area>` from the org chart; or emails. Several, comma separated, mean "any of them". Without it, everyone |
| after | no | after which section of the ritual (table below; `topo` is right after the title). Without it, the one in the "no after" column |
| order | no | order among sections with the same `after`, 0 to 99: lower first; ties by folder name. Without it, 50 |
| tools | no | the tools the section calls; if one is missing in the session, the section shows one line |
<!-- apps -->
| app | no | the slug of an InHouseCloud app; the `tools` are its own, `<app>__<tool>`. Someone with none of them does not see the section, nor the missing-tool line |
<!-- /apps -->
| docs | no | support documents, as in a skill |

| Ritual | Sections (`after`, and what can be hidden) | No after |
|---|---|---|
| bomdia | `topo`, `hoje`, `fila`, <!-- agents -->`agentes`, <!-- /agents -->`posso`, `faxina`, `cobrar`, `decidir`, `time`, `aguardando`, `saiu`, `atribuidas`, `chegou`, `reunioes`, `novidades`, `saude`, `pacote`, `ajustar` | `novidades` |
| fechar-pacote | `topo`, `fechado`, `cobrancas`, `fechar`, `chegou`, `reunioes`, `sugestoes`, `update`, `amanha` | `amanha` |
| sextou | `topo`, `revisao`, `pacote`, `feito`, `updates`, `aberto`, `proxima`, `sinais`, `saude`, `reunioes`, `escapou`, <!-- agents -->`agentes`, <!-- /agents -->`prioridades` | `proxima` |

The ritual's own section titles work too (`Your queue`, `Still open`), in English or
Portuguese, and the English ids (top, today, queue, <!-- agents -->agents, <!-- /agents -->review, next-week, ...).

The body uses level-2 headings, in English or Portuguese. Collect and Present are required;
Queue, Suggestions and Write are optional.

- **Collect** (Coletar): which tools to call and with what arguments: the ritual's window
  (the brief's, the wrap-up's or the week), the person's email, filters. Read-only.
- **Present** (Apresentar): format and maximum items. An empty section is omitted.
- **Queue** (Fila): what goes into Your queue (bomdia) or the Three priorities for Monday
  (sextou), with deadline or priority. Without it, nothing.
- **Suggestions** (Sugestões): `kind` and `rule` of each `tracker_create_suggestion`; in the
  brief they count toward its cap of 10. Without it, none.
- **Write** (Gravar): what goes into the ritual's page (`wiki/daily/` for bomdia, the
  `## Fechamento` of `wiki/daily/` for fechar-pacote, `wiki/weekly/` for sextou) under the
  section's title. Without it, what appeared in the output.

Example, in `skills/in-production/SKILL.md`:

```
---
name: in-production
title: In production
description: What went to production since the last brief.
section_of: bomdia
days: weekdays
for: all
after: novidades
tools: example_list_deploys
---

## Collect
example_list_deploys(since=<window start>).

## Present
Totals per module in one line; up to 5 highlights; reverts always. Information only.
```

**Running a section** (the same in the three rituals): after the ritual's collection, each item
of `company_sections`, in order. It applies today if the weekday, in the person's time zone, is
in `days`; it applies to them if `for` has `all`, `leaders` (someone has their email as
`manager_email` in `wiki/org.md`), `area:<Area>` (their area in the org chart) or
`email:<email>` (theirs). A section that does not apply is left out. For those
that apply, check that the `tools` are in the session and follow the section's `text`<!-- apps -->; a
section with `app` follows the brief's app rule<!-- /apps -->. A missing tool or an error: the section shows
in one line, with title and reason, and the ritual goes on. The section goes right after the
ritual's `after_title` section; with `after` set to `topo`, right after the title.

**Hiding default sections**: the admin lists in `skills/rituals.json` of the Playbook the
sections of the server's output the company does not want, per ritual, with the ids above:

```
{
  "sextou": {"hide": [<!-- agents -->"agentes", <!-- /agents -->{"section": "saude", "for": "area:Operations", "days": "fri"}]},
  "fechar-pacote": {"hide": ["sugestoes"]}
}
```

An item with `for` and `days` hides only for whom and on the days they apply (same format as
sections). The ritual's `os_get_skill` returns what applies in `hidden_sections`: the section is
left out, with the collection that only serves it. The **core** never hides:
the domain check, privacy, never sending, approval before writing to the tracker, the
`wiki/log.md` line (the window marker, written under `brain.md` → Automatic notes) and the call that counts the daily brief. Trying stays
out, with a warning to admins (`core_section`); so do a section that does not exist
(`unknown_section`) and a wrong format.

**Layer order**: the server's default, then the company's changes (sections and hidden ones),
then each person's preferences for the rituals in their `BRAIN.md`, which win inside the rituals.

Company values (target, deadline, channel) are written in the section itself. A section never
changes the ritual's rules: domain check, privacy, never send, approval before writing to the
tracker. An invalid section (`days`, `for`, `after` or `tools` out of format, a body without
Collect or Present, a ritual that takes no sections<!-- apps -->, an `app` with a tool that is not its own<!-- /apps -->)
stays out, with a warning to admins; the ritual goes on with the others. Each ritual takes up
to 8 sections: saving a ninth in `skills/` is refused (`too_many_sections`, listing the ones there);
`brain_push` returns in `company_skill_warnings` the warning of a saved section left out for any
other reason.
The page
`wiki/rituals/pacote-do-dia.md` still says, in prose, how the company wants the ritual; what
runs in the brief are the sections.
