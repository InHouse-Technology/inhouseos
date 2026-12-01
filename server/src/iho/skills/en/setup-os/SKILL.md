---
name: setup-os
description: Validate the company direction, record the admin’s profile, define company connectors and open their first daily brief.
when: a person asks to "set up the company", "setup-os", or types /setup-os
aliases: configurar-empresa
docs: company.md, brain.md, tracker.md, compass.md, armadilhas.md
---

# /setup-os

## Opening

Before replying, use this turn's `iht_status` result or call the tool
when available to check the active company and InHouseOS availability.
Use `iho_whoami` to verify the authenticated human and
their admin permission. For direct access, use the authenticated instance.
If the company is unclear, ask them to select it. If access or permission is
missing, explain how to fix it and stop. The connector is **{{connector_url}}**.
Registration, domain proof and hosting happen before setup.

Read the supporting documents, `brain_status(brain="company")` and `os_get_compass`
in the background. Before the first setup the Playbook does not exist yet
(`repo: null`) and the Compass is empty: that is the starting point, not an error,
and is not mentioned. Resume only what is missing or requested. Write shared documents
in the company's language. Use server tools and follow the sensitive search exclusions
in `company.md`.

Reply with the welcome message below, in the person's language, keeping its headings,
items and order. Replace `<email>` with the one from `iho_whoami`, `<period>` with a
suggested period following `compass.md` and `<assistant>` with the name of the product the
person is talking to you in (Claude, ChatGPT, Codex, Cursor...); if you do not know which,
use "your AI assistant". If a step is already done (Compass published,
row in `wiki/org.md`, connector policy confirmed), mark it ✓ in the plan and ask the
question of the first pending step. Leave out technical status, tool names and expected errors.

After each finished step, open the next reply with one progress line, before the
question, with the number and name of the outline's steps. Example: “✓ Step 1 of 4
done: Compass. Now step 2 of 4: your title and manager.” At step 3, say it is the last
one of the company setup and that your Second Brain comes next.

```markdown
# Welcome to InHouseOS

Let's set up **{{company}}** on InHouseOS with you (<email>, admin).

### What it is
InHouseOS is a set of tools that helps <assistant> run the company with you. It has
four parts:
- **Second Brain**: one per person, private. Not even the company's admins read it.
- **Playbook**: how the company works: processes, policies, org chart, rituals and who owns
  what. The whole team reads it; only people with write access change it.
- **Tracker**: work actions and decisions between people, visible to those involved.
- **Compass**: the team's focus for the period and the rules for how <assistant> orders
  each person's day and how far it acts alone.

### Where the company's data lives
- **{{company}}** has a server of its own, with no other company's data.
- Everything is Markdown files in a git repository, which you can export at any time.
- <assistant> reads only the sources the company authorizes, and nothing is imported without your ok.

### What we'll do (about 15 min)
1. **Compass**, about 2 min: the period and one or two priority projects. If you are
   starting with one team, they are that team's priorities. The rules for <assistant>'s
   ordering and limits come with the InHouseOS defaults. You see the whole draft
   before it is published.
2. **Your title and manager**, 1 min.
3. **Team connectors**, about 2 min: which tools the team uses for email, calendar and chat.
4. **Your Second Brain**, about 10 min: create your brain, pull in your tasks and set up
   your first daily brief.

Nothing is saved without your approval. If you stop halfway, what you approved stays
saved and we pick up at the next step.

[Privacy Policy](https://inhouse.technology/privacidade?lang=en) · [Terms of Use](https://inhouse.technology/termos?lang=en)

If you have any question about the product, just ask.

**To start:** what period should the Compass cover? I suggest <period>.
```

## 1. Validate the direction

The opening already asked for the period. With the answer, ask one question only:
“What are the one or two most important projects or priorities for this period?” Accept
up to five, but do not ask for more than two. If the company is starting with one team,
they are that team's priorities; the whole company's goals can come later.

Do not ask for the rest. Fill in the defaults and show them in the draft:
- weight 3 for every priority, unless the person tells them apart;
- owner: the person setting up, unless they name someone else;
- reason: only what the person says, without asking;
- criteria, delegation and signals: those in `compass.md`;
- editors: the protocol defaults (admins and C-level), with no `editors:`.
Keep the protocol prohibitions and history.

Before the draft, explain in a few lines, without the technical names, what the
Compass holds besides the priorities:
- **prioritization criteria**: the order in which the assistant builds each person's day;
- **assistant limits**: what it does alone, what it drafts for the person to send and
  what it does only with confirmation;
- **prohibitions**: what it never does, the same for every company.
Say that criteria and limits come with the InHouseOS defaults, apply to the whole team
and can change later with /compass.

Show the draft with version, validity, owner, maintainer, priorities, criteria,
delegation, editors and history. Mark criteria and limits as “InHouseOS default”,
each with one line on what it is for. Once approved, call `brain_bootstrap(brain="company")`,
read the head with `os_get_compass` and publish with `os_set_compass(text=<approved>, base_head=<head>)`.
Read back to verify. On conflict, reread and reconcile before writing.

## 2. Title and manager

Read the person's row in `wiki/org.md`. If incomplete, ask: “What’s your job
title, and who do you report to, if anyone?” Ask for a work email only if needed
to identify their manager. Use `org_set_me` without asking for a department.
A new reporting line stays pending until the manager confirms it in their brief.

## 3. Company connectors

Default to the proved domain **{{domain}}** and keep approved domains
(**{{account_domains}}**). Ask only if the company uses another corporate domain
for its sources. Never pre-fill public mail provider domains
({{public_mail_domains}}) or assume the admin’s email domain belongs to the
company. Accept only plain lowercase domain names.

Ask one question only: “Which tools does the team use for email, calendar and chat?
If you use documents or meeting notes, name them too.” Suggestions: {{connectors}}.
Notes: {{meeting_notes}}. Current policy: {{required_connectors}}. Recommended:
{{recommended_connectors}}. If a policy is already confirmed, keep it and change only
what the person asks.

Do not ask what is required, how to activate, who helps or about exceptions. Record each
connector as recommended (`required: false`), with `how` “Assistant settings →
Connectors”, `help` the email of the person setting up and `exceptions: []`. Say in one
line that a connector can become required later, by asking for it in setup-os.
An empty list requires confirmation. Check only workspace
metadata until domain and consent are verified under `company.md`. Show the
workspace and its domain. Never import automatically.

Once approved, write `wiki/policies/connectors.md` and `wiki/settings.json`
together using `brain_push` with the head you read. Keep other keys. The
human-readable policy uses `status: confirmado`. Use this structure:
```json
{"connectors":{"status":"confirmado","updated":"YYYY-MM-DD","by":"<authenticated email>","account_domains":["acme.com"],"items":[{"category":"email","connector":"Gmail","required":true,"how":"How to activate","help":"Who helps","exceptions":[]}]}}
```
Categories are `email`, `calendar`, `chat`, `documents`, `notes` and `other`.
Each exception has `who` and `reason`. Read both files back. On conflict,
reread and reconcile.

## 4. First personal brief

Check the Compass, profile, policy, index, suggested rituals and tracker
(`tracker_list_projects` and `tracker_list_actions`) in the background.
Show only pending items. Do not sweep or call `tracker_digest` before personal setup.

Once the company is ready, call `os_get_skill(name="setup-brain")` and continue in
this conversation with a short transition. Carry the context that this is the
admin’s first brief so setup-brain can offer the action to invite the team.
