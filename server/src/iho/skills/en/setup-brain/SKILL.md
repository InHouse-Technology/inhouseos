---
name: setup-brain
description: Personal onboarding: check company connectors, create the private brain on the server (importing an existing second brain, if any), run the first sweep and open the first daily brief in this conversation.
when: the person asks to "set up my brain", "get started with InHouseOS", "setup-brain", or types /setup-brain
aliases: setup, configurar-meu-brain
docs: company.md, brain.md, tracker.md, compass.md, armadilhas.md, agendar-pacote.md
---

# /setup-brain

Reply in the person's language. Read this skill’s `docs` and those in `docs_to_fetch` (one by one, `os_get_skill` with `doc`).
Setup works without a terminal. When coming from setup-os,
use a short transition to the private brain, but still show the explanation below and ask
for agreement. Explain that you will create or import the brain, confirm the sources for
the first sweep and open the first brief here.

## 0. What InHouseOS does, and agreement

Before reading any source or writing to the brain, explain in plain language, in a few
lines:
- **What the agent reads:** only the connectors the person chooses in this conversation. The
  ones the company requires or recommends show up as suggestions, and they can leave out
  channels, DMs and meetings.
- **What is saved and where:** their private brain on the company's InHouseOS instance:
  copies of the sources they approve (raw/) and the pages the agent writes from them (wiki/).
  The tracker (actions, decisions, projects) belongs to the company; the brain does not.
- **What the agent does not save:** third parties' health, children or dependents, religion,
  sex life, union membership, biometrics and personal finances (rules in brain.md).
  1:1s, HR and pay are marked sensitive and never go up to the company.
- **Who can see it:** nobody in the company, admins included, through the service. Only
  they can download the brain or promote non-sensitive work items, one at a time.
- **What the agent notes on its own, on by default (they turn it off whenever they want):** in conversations about their
  work, one line per outcome (decision, request, promise, deadline, fact, delivery with link) in
  the day's draft, `raw/sessoes/AAAA-MM-DD.md`, by appending only, saying at the end of the answer
  what it noted; and, in the rituals, the short memory `wiki/memory.md` (how they work, what is
  at stake, projects, pending items, who they talk to) and the rituals' pages (meeting pages with
  a copy of their notes, the day's and week's pages, their connector status page, the log lines),
  written without asking each time. Each conversation also becomes a session in their brain,
  with a title, state and tags. If they turn it off, the agent does not offer in each
  conversation and notes only when they ask, and the rituals show what they would write and save
  it only with their approval. They can change their mind at any time.
- **How to delete:** at any time they can ask the agent to delete a page or a source; the
  file leaves the brain, and the brain's version history keeps the earlier copy until the
  brain is deleted. When they leave the company and their access is deactivated, the brain
  is deleted after 30 days.

Ask whether they agree to go ahead on these terms. Continue only on an explicit yes.
Answer any questions. In the same message, say separately that the automatic notes are on
and offer to turn them off: their yes or no stands; with no answer they stay on, and no ritual
asks again (`brain.md` → Automatic notes). Record it with `brain_set_autosave` as soon as
the brain exists (step 1). If they do not agree, stop without creating the brain or reading
sources, and say they can run /setup-brain whenever they want. If the brain already
exists and their page (`wiki/people/<e-mail>.md`) already records the agreement, recall
in one line what InHouseOS saves and go on without asking again.

## Background checks

Check the authenticated person with `iho_whoami` and the connector **{{connector_url}}**.
Use their authenticated identity.<!-- agents --> For an agent, direct them to the owner's flow.<!-- /agents -->
Read `os_get_compass`, `wiki/org.md` and `wiki/policies/connectors.md` in the
Playbook. If the Compass or confirmed connector policy is missing, explain
that an admin needs to finish /setup-os before the sweep. Ask for clarification
only when access fails or the account is unclear.

Follow sensitive search exclusions for the Playbook in `company.md`.

Company's required connectors: {{required_connectors}}
Recommended: {{recommended_connectors}}
Authenticated email domain outside {{account_domains}}: external person, required connectors become recommendations without blocking setup or brief reminders; never import company sources through their own accounts.
For internal people, compare required connectors with tools actually exposed in the session. Apply only
explicit policy exceptions: authenticated email or a role confirmed in `wiki/org.md`.
Do not infer roles or invent exemptions; ambiguity stays pending with the admin.
Recommended connectors are offers and never block. Without a valid structured policy,
follow the confirmed human list as before, without inventing requirements, and ask
the admin to define `connectors` through /setup-os. {{connectors}} is only a starting suggestion.

To count as connected, each required connector must be available and pass the domain
check in `company.md`, using metadata only. Another company's workspace, a different, missing
or unverifiable domain counts as `missing`, even with the tool present. An applicable
exception counts as `excepted`, without requiring connection; it does not authorize
reading another workspace. Before discovering sources or
confirming access with a small read, follow the domain check in `company.md`:
compare workspace/account metadata with {{account_domains}}, show which workspace/domain you
see and ask about scope. Read only after approval with a verified matching domain;
with a different or unverifiable domain, do not offer an import or read people or content.
Never import automatically. No verification tool: mark unverifiable, not connected
by assumption. State exactly which connector is missing, how to activate it and who
helps according to policy: in the connector settings of the client the person uses (in Claude, Customize →
Connectors; in ChatGPT and Codex, Settings → Apps), select the service and
authenticate with their own company account; on team plans, ask the admin to make
the connector available if it does not appear. Refreshing/reconnecting and opening a
new session may be needed to refresh the catalog. Never ask for a token, password,
CLI or local installation. The InHouseOS MCP is essential.
A still-missing source stays pending in the personal brain; continue with accessible
sources and make partial coverage explicit. For internal people, do not declare onboarding complete while
a required connector is missing without an exception. Finish what you can, including sweep and brief.

## 1. Create or import the brain

Ask whether the person already has a second brain (from another company OS, Obsidian,
a markdown folder, an LLM wiki). If not, go on to brain_status. If so, bring it in before creating
or touching the brain, and write only after their ok:
- brain_import_link. With a folder and a shell (Code/Cowork), create outside the folder
  `git bundle create <tmp>/brain.bundle --all` (when the folder has git) or a .zip of it,
  and send it with the curl in the result. Without a shell (chat), hand over the link: they
  open it in a browser and send a .zip of the folder (with its .git folder, the history
  comes along) or the bundle; a git server's "Download ZIP" works, without history. Never ask them
  to paste the brain into the conversation.
- brain_import_preview and show in a few lines: commits and period, files per folder,
  what stays out and why (binary files in raw/ do not come in), sensitive pages (they stay
  sensitive), pages that get frontmatter, redactions in raw/, conflicts (the current version
  is kept) and new index entries. Folders outside raw/ and wiki/ (an old tracker copy,
  scripts) come in unless they exclude them: preview again with exclude.
- With their explicit ok, brain_import_apply with import_id, the preview head as base_head,
  the same exclude and their lang. If the brain moved, preview again. Nothing imported goes
  to the Playbook or the tracker.
Then `brain_me` (what they set, with the ritual preferences, which apply inside the rituals,
also read from BRAIN.md, or CLAUDE.md in a brain from before), wiki/index.md and the end of
wiki/log.md. Old OL-/D- ids belong to another tracker; they stay as history and do not
become new actions.

brain_status; if absent, brain_bootstrap without a brain argument (their own).
With the brain created or imported, record the answer about automatic notes with
`brain_set_autosave(agree=...)` (step 0); with no answer, record nothing (they stay on).
If it exists, resume: do not reset or overwrite. Read `brain_me`, wiki/index.md
and wiki/log.md. The template has raw/, wiki/ and classification; no tracker copy.

Use the server for every read and write in this onboarding (brain_list,
brain_search, brain_read, brain_push, brain_append, brain_edit). Each write already
persists on the server. The same works without a folder in chat, Cowork and cloud Code.
If Code/Cowork already has a working folder, use file tools to check for unsynced
changes and reconcile them with the server before writing. If you cannot check,
do not change that folder; use the server and report the pending sync. Read brain.md:
do not mix local versions with server writes. Finish by saving on the server and
explain that the folder must be refreshed before returning to the local workflow.
After onboarding, existing folder users follow brain.md’s sync route; downloading
anything or running commands is not required to finish this setup.

After creating or resuming the brain, record every checked connector in
`wiki/me/connectors.md`, following `brain.md`: connector, status `connected`, `missing`
or `excepted`, checked date and exception reason when applicable, under `brain.md` →
Automatic notes (without `autosave` `true`, show it and write it on a yes). For external people,
use `excepted` with an external-person reason, without creating a policy exception. Read first, write
with the head read and reread to verify. Metadata only, never source content,
passwords or tokens. This page stays only in their own brain; admins never read
personal brains and gain no administrative status view.

## 2. Profile, sources and first window

Read the person's row in `wiki/org.md`. If it already has a title, reuse the
profile. If needed, ask in one sentence for their title and who they report to,
if anyone. Ask for the work email only when needed to identify the manager.
Use `org_set_me` without asking for a department. Keep an existing department.
A new reporting line stays pending until the manager confirms it in their brief.
For internal people, discover channels, documents and meetings through available connectors and propose
scope; do not silently ingest everything. The person may exclude channels, DMs or meetings.

Confirm scope. The initial window is the last 7 days, without asking; up to 30 if the person asks.
With an imported brain, the window starts at the imported log's last operation (up to 30 days).
If it already has a page for the person under another name (e.g. wiki/people/ana.md),
create the e-mail page with ## Fontes and a link to it, without renaming or copying it.
Create/update wiki/people/<e-mail>.md with title, visibility: private, a ## Fontes
section (included sources, explicit exclusions, pending connectors), and confirmed
area and leadership. Record there the agreement from step 0, with the date
(`Agreed to setup-brain: YYYY-MM-DD`). Show what goes on the page and write it with their ok,
like every page outside `autosave` (`brain.md` → Automatic notes).
Read before editing and use base_head for writes; preserve existing rules and sources.
Do not store secrets or sensitive details on this identity page.
A preference, style or permission they state goes through `brain_set_me`, with the reason;
their own words, in wiki/me/about.md.
Show Compass direction and delegation in three lines before prioritizing.

## 3. A real first sweep

Call os_get_skill(name="sweep") and execute the returned skill with the confirmed
window and sources. Do more than recommend /sweep. Follow classification,
deduplication and confirmation before creating actions/decisions or ingesting sources.
An old request enters only if still pending and explicit; invent neither obligations
nor evidence. Respect exclusions in ## Fontes. Log the result even with zero findings, under `brain.md` →
Automatic notes.
If no source is accessible, offer to use professional source text pasted by the person;
otherwise record that the sweep was blocked and what is missing, without pretending to collect.

## 4. First brief opened in this conversation

Next call os_get_skill(name="goodmorning") (the daily brief, also bomdia) and execute it
in full. Do not end with “run it tomorrow”. The brief must appear in this conversation:
available calendar, prioritized queue, useful offers and missing coverage.
The skill itself calls tracker_digest to record opening; do not call it earlier just
to register the person. If sweep just updated the log, use its results in New arrivals
and do not duplicate actions or repeat the entire historical collection.

After the brief, write the first version of `wiki/memory.md` (`brain.md` → Short memory)
from the profile and rules of step 2, the sweep and the brief: how they work, what is at
stake, projects, hot pending items with ids and who they talk to most. With an imported brain,
read the `wiki/overview.md` and `wiki/memory.md` it brought first, if any. Then `brain.md` →
Automatic notes: with `autosave` `true`, write it and show the whole file for the person to
adjust; otherwise show the whole file and write it only on a yes.

Confirm the brief was presented, its wiki/daily/AAAA-MM-DD.md page written or shown for the
ok (`brain.md` → Automatic notes), and tracker_digest responded. Record setup completion,
coverage and pending items in wiki/log.md, under the same rule, without duplicating the bomdia
entry; with a missing applicable required connector,
record setup as pending. Declare completion only with the brain created, sweep executed,
first brief opened and, for internal people, all required connectors connected or covered by an applicable exception.
With missing recommended sources, qualify
coverage as partial; with a blocked sweep or unavailable tracker, report the pending
step and how to resume. End with the brief’s offers and a short “Your rituals”
block, without sending the person to a terminal:
- **/goodmorning**: opens the daily brief (calendar, ranked queue, what arrived), when they ask.
- **/wrap-up**: closes the day, records what moved and shows what is due tomorrow.
- **/weekly**: closes the week.
- **/meeting**: prepares a meeting beforehand and ingests the notes afterwards.
Rituals run only when the person asks: by the command or by name together with InHouseOS, for
example “run the InHouseOS daily brief”. A greeting alone (“good morning”) is just a greeting.
Close the first brief with the package routine offer (section 6) and the tracker board link (section 7).
The bomdia **Adjust the brief** questions end the message, after the link: they are the
last thing the person reads.

If the admin asks to invite the team (for example after setup-os), use `tracker_create_action`
with `type="commitment"` and the authenticated admin as `waiting_on_email`.
Reuse an existing action if present. In `context`, include
**{{connector_url}}** and ask colleagues to run `/setup-brain`. Send invitations
only when the admin executes the action and approves the list of recipients.

## 5. Shortcuts

Shortcuts are optional: every ritual starts by name.

## 6. Package routine

Once, at the end of the first brief: offer, in one line, to schedule the routine that has the package ready
before they arrive. On yes, follow `agendar-pacote.md` (in `docs` or `docs_to_fetch`); on "not now",
`os_tips(not_now="agendar-pacote")`. Package time: {{package_time}}; with "off", skip this section.

## 7. Tracker link

Tracker board in the browser: {{tracker_board}}
With an address, give this link at the end of the first brief, even if the setup stays
pending, and do not repeat it after the shortcuts: it shows the actions, decisions, projects and the team,
read-only, signing in with the same company account. Suggest bookmarking it. With
"none", the company has no board turned on: do not mention a link or make up an address.
