---
name: compass
description: Read or update {{company}}’s Compass, the direction every agent follows (the period’s direction, priority criteria, delegation levels, management signals).
when: the person asks "what is the priority now", "what is the direction", asks to review the period’s direction, or types /compass
aliases: direction, period-direction
docs: brain.md, company.md, tracker.md, compass.md, armadilhas.md
---

# /compass

The Playbook is not a place to search for sensitive matters (HR,
pay, health, personal life, 1:1s or offboarding). Do not run these searches; follow the
logging transparency and exclusions described in `company.md`.

The published Compass is the Playbook’s `wiki/compass.md`, read with `os_get_compass`. It
replaces the suggestions in `compass.md` wherever it defines something, without overriding the
protocol’s prohibitions. Respond in the person’s language. Read the whole Compass before
anything else, and this skill’s `docs` and those in `docs_to_fetch` (one by one, `os_get_skill` with `doc`).

## Read (anyone)

`os_get_compass`. Answer with the period’s direction in weight order and the criterion that
applies to the question. Cite the version and the head. Period expired: use the latest
direction, say so in one line and say someone with publishing permission reviews it. No Compass
(`configured=false`): say so, follow the defaults in `compass.md` with weight 1 for everything
and point to who publishes (admin or C-level, with this skill or setup-os; with a published
Compass, also a person named in `editors:`).

## Update

This flow also starts when the person accepts the suggestion to update the Compass
(`compass.md` → A priority stated in conversation), with the conflict in interview item 2, 3 or 4.

Before the interview, call `iho_whoami`: `compass_editor` says whether the person can publish.
Publishing is `os_set_compass`: an active human admin, active human C-level member, or active
human member named in `editors:` of the already published Compass. Agents never publish.
With `compass_editor=false`, follow the interview and step 2, and hand the finished text to
one of those people to publish.

Short interview, one question at a time:

1. **Period**: until when this direction applies.
2. **What must happen** in this period: up to five projects or themes, weight 3. For each: owner
   (an email at {{domain}}), tracker slug (or "create") and why now, in one line.
3. **Important, not urgent**: weight 2, same structure.
4. **What leaves** the previous direction, if any, and why.
5. **Did any criterion, threshold or delegation level change?** Only if the person brings it
   up. No change may authorize what `compass.md` → Never prohibits.

Then:

1. Reread the Compass now (`os_get_compass`; `armadilhas.md`) and build the new version on the
   text you read: bump `version` (`AAAA-MM-DD.n`) and `period_end` if it changed, and add a line
   to `## Histórico` saying what changed and who decided. Never delete a history line.
   To name or remove an editor, edit `editors:` in the front matter, a YAML list of emails
   (for example, `editors: [person@{{domain}}]`). Only someone who can already publish does this.
2. Show the whole new document. **Wait for approval.**
3. `os_set_compass(text, base_head=<head read in step 1>)`. Conflict: someone published first;
   reread, redo it on the new text and show it again. Refused for permission: say so in one
   line and hand over the finished text.
4. For each project in the direction: no project in the tracker (`tracker_list_projects`),
   offer `/new-project`; with a project, mirror the priority (weight 3 → priority 1, 2 → 2,
   1 → 3) with `tracker_update_project(slug, priority)`. Whoever can publish can also change
   this priority. Refused: the log line says the mirror is pending and with whom.
5. `wiki/log.md` of the person’s brain: `## [AAAA-MM-DD] compass | <version>: <what changed>`,
   under `brain.md` → Automatic notes (with `autosave` `true`, write it and say so; otherwise show it and write it on a yes).
