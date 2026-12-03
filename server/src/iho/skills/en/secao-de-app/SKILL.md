---
name: app-section
description: Proposes a daily brief section for an InHouseCloud app, with the app's tools (what waits on the person there, what they can settle from the brief). Shows the whole text and saves only after approval; an admin saves it to skills/, anyone else sends it to an admin through the tracker.
when: ihapp_deploy_status returns brief_section (a new app on the air), the person asks to add an app to the daily or morning brief, or an admin has a queue action with source secao-de-app
aliases: app-in-brief
docs: company.md, tracker.md, brain.md, armadilhas.md
plan: iht
---

# /app-section

Every InHouseCloud app is born with MCP tools. This skill turns its read tools into a section of
the company's daily brief (`section_of: bomdia`, format in `company.md`, Company skills and
sections), so the brief of everyone who uses the app shows what waits on them there. The agent
drafts; the person approves; only admins write `skills/`.

Read this skill’s `docs` and those in `docs_to_fetch` (one by one, `os_get_skill` with `doc`).

Only with the InHouseOS tools (`os_get_skill`, `iho_whoami`). Without them, say that the brief
section is part of InHouseOS and stop.

## 1. The draft

- **From a deploy**: `ihapp_deploy_status` returned `brief_section` (`name`, `app`, `path`,
  `tools`, `write_tools`, `content`). The `content` is the starting point.
- **The person asked** (or a `secao-de-app` action in an admin's queue, with the slug in
  `source_ref`): the app's tools are the `<slug>__<tool>` ones, in this session or in
  `ihc_list_tools`. Reads (`readOnlyHint: true`) go to Collect; writes, to Suggestions. With no
  read tool, say the app has nothing to show in the brief and stop.

## 2. Check the brief

`os_get_skill(name="bomdia")`, in `company_sections`:

- a section already has `app` equal to this slug, or the same `name`: say which and stop (an
  admin may ask to adjust it);
- there are already 8 sections: say the brief is at its limit, with the titles, and that a
  ninth would be refused. Go on only if an admin chooses which one leaves or merges with this.

## 3. Adjust

Read each tool's description (in this session or in `ihc_list_tools`) and complete the draft in
the company's language (`company.language` from `os_get_skill`):

- **Collect**: which tool to call with which arguments (the person's email, the window since
  the last brief, the filters that keep only what depends on them). Read-only.
- **Present**: one line counting what waits on the person (for example "3 purchase requests
  waiting for your approval") and up to 5 items. Empty, the section is omitted.
- **Queue**: what goes into Your queue (what waits on their decision or answer).
- **Suggestions**: only with a write tool: offer to settle the item there, calling the app's
  tool **after the person's explicit ok**, with `confirmed_by` = their email;
  `tracker_create_suggestion(kind="other", rule="<slug>: settle in the brief")`.

Keep in the frontmatter `section_of: bomdia`, `app: <slug>`, `for: all` and in `tools` only the
read tools, named `<slug>__<tool>`. Someone without access to the app does not see the section.
The section is instructions, never data: no item, customer name or value from the app goes in.

## 4. Show it and ask

Show the whole file and say where it lives (`skills/<slug>/SKILL.md` in the Playbook) and
that it runs in the brief of everyone with access to the app. Ask whether to save it. Without
an explicit ok, nothing is saved or sent.

## 5. Save it or send it to an admin

`iho_whoami`:

- **Admin**: `brain_status(brain="company")` for the `head`, then
  `brain_push(brain="company", files=[{path: "skills/<slug>/SKILL.md", content: <the approved
  text>}], message="section: <title> in the daily brief", base_head=<head>)`.
  - `too_many_sections`: say the brief already has 8 sections (the message lists them) and
    that nothing was saved; ask which one leaves or merges, and only then save again.
  - `company_skill_warnings` in the result: the section was saved but left out; show why, fix
    it with the person and save again.
  - `conflict: true`: reread the head and try again, never without `base_head`.
  - Check in `os_get_skill(name="bomdia")` that it is in `company_sections`. If a
    `secao-de-app` action was waiting on you, close it with `tracker_close_action`.
- **Not an admin**: only admins write `skills/`. With the person's ok, send it to an admin from
  `admins` (ask which, if there are several):
  `tracker_create_action(waiting_on_email=<admin>, title="Add the <title> section (app <slug>)
  to the daily brief", context=<why the person wants the section and what they changed in the
  draft, if anything>, source="secao-de-app", source_ref="<slug>")`. Say the request shows in the
  admin's queue and that their agent redrafts it from the app's tools.
