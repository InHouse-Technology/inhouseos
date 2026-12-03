---
name: project-update
description: Build a project’s cycle update (status colour, what changed, help from leadership, focus, end date) from what happened since the last one, for the owner to just confirm; also shows the project report for the meeting.
when: the person says "update the project", "project update", "project report", "how are the projects", or types /project-update
aliases: update-project, project-report
docs: brain.md, company.md, tracker.md, compass.md, projetos.md, armadilhas.md
---

# /project-update

Before reading people or content from connectors, follow the domain check and consent
in `company.md`: show the workspace, compare it with {{account_domains}} and wait for approval.
A different or unverifiable domain blocks reads and import offers.

The Playbook is not a place to search for sensitive matters (HR,
pay, health, personal life, 1:1s or offboarding). Do not run these searches; follow the
logging transparency and exclusions described in `company.md`.

Respond in the person’s language. Read this skill’s `docs` and those in `docs_to_fetch` (one by one, `os_get_skill` with `doc`), especially `projetos.md`.

## Which project

- The person named the project: use the slug (`tracker_list_projects` if they gave the name).
- They did not: `tracker_list_projects(status="active")` and keep those they own. Show each with
  `update_status` (late first, then due, with the deadline) and update those that are `due` or
  `late`, one at a time. Nothing to do: give the next deadline in one line.
- They asked for the report: follow **Project meeting report** in `projetos.md` and stop.

## Update

Follow **Build the update draft** in `projetos.md`: baseline from the last update, what happened
since with sources, draft of the fields, the person’s approval, `tracker_post_project_update`.
The project’s yardstick is its `kickoff` in the tracker; if the field is empty, the project’s
old Playbook page (`kickoff_ref`), read-only. The update never writes to the Playbook.
Then one line in `wiki/projects/<slug>.md` of the person’s brain (`DATE — colour — summary`)
and in `wiki/log.md`: `## [AAAA-MM-DD] update-projeto | <slug>: <farol>`. Folder on disk: the
backup at the end of `brain.md`.
