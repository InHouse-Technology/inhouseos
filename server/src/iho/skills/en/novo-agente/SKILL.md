---
name: new-agent
description: Creates a personal agent through the conversation. It understands the recurring request, checks whether an agent already exists for it, drafts the definition (inputs, tools, limits, the owner's ok), publishes with the person's ok, offers a test action and, when the person's agents routine is not running, offers to create it every 3 hours.
when: the person says "new agent", "create an agent", "I want an agent for…", or types /new-agent; also when /weekly suggests an agent and they accept
aliases: create-agent
docs: tracker.md, armadilhas.md
plan: agents
---

# /new-agent

A personal agent is a recurring request written as steps, which runs with the owner's access
and under the owner's responsibility. It lives at `personal-agents/<email>/<slug>.md` in the
Playbook. It has no identity of its own: its writes are made in the owner's name.

Only with the `personal_agent_*` tools. Without them, say personal agents are not available on
this InHouseOS and stop.

## 1. Understand the request

Ask one thing at a time, only what is still unclear:

- **The request**: what reaches the person, from whom and how often. Ask for a real, recent
  example (a thread, action or email link).
- **The outcome**: what changes in the world when it is done, and how to check it worked.
- **The inputs**: what must come in the request to start without asking anything.

Before going on, `personal_agent_list`: if an agent (theirs or a colleague's) already has that
`description`, show it and suggest using it or asking its owner, instead of creating another.

## 2. Draft the definition

- **`tools`**: the exact tool names, which you see in this session's connectors. Tell reads from
  writes. A tool that does not exist stays out: say what would be missing.
- **Steps** in the body, in order: resolve the data (ids, names), read the current state,
  **preview**, **ask for the owner's ok**, **apply**, **check** and note it on the action. The
  routine looks for these points: up to the ok it prepares and proposes; after the ok it applies
  and checks.
- **`limits`**: the allowed scope (which targets, which values, how much at a time) and what it
  never does (delete, send messages, touch anything outside the target).
- **`approval`**: every write asks for the owner's ok. More autonomy comes later, from the agent's
  track record (`personal_agent_usage`), not from the creation chat.
- **`inputs`**: lowercase names with `_`, a short description and `required: true` only for what
  blocks starting.

The file is Markdown with YAML frontmatter (`name` of 2 to 80 characters, a one-line `description`
of up to 300, `inputs`, `tools`, `limits`, `approval`; no other key) and a nonempty body with the
steps.

## 3. Publish

Show the whole definition and say, in one sentence, that it will run with the person's access
and under their responsibility. **Only with the ok**, `personal_agent_save(slug, text)`. The slug
is short, lowercase, with hyphens. If the server refuses, show the error and fix it with them.

## 4. Test

Offer a small test with a real case. Propose the definition of done and ask the person to
confirm before execution. Only then open the action with
`tracker_create_action(waiting_on_email=<the person>, personal_agent=<ref>, done_definition=<confirmed outcome>,
title=<the request on one line>, context=<the inputs that do not fit in the title and the why>)`.
The routine's next run will prepare the proposal and wait for their ok on the action page
(Approve button) or in the chat.

## 5. The routine

Agents run in a routine in the person's own Claude account: a scheduled task that fetches
`/my-agents` and handles all their agents. InHouseOS stores no Claude credential and starts
nothing.

1. Check `routine_last_run_at` for their agents in `personal_agent_usage` (`owner` equal to
   their email; an admin gets everyone's). If it is from today or the last working day, the
   routine already runs: say so and finish.
2. If it does not run (empty or old), offer to create it. The default proposal:
   - **name**: `my-agents`;
   - **when**: every 3 hours on working days, during working hours (9am, 12pm, 3pm and 6pm in
     their time zone). They can ask for every 2 hours or other times. Each run opens a new
     session, short when there is nothing to do;
   - **connectors**: only the InHouseOS one and those their agents' tools use. The InHouseOS one
     is the connector in this session that has `os_get_skill`. Use the name it has in their
     account, which may be a company gateway and not the address {{connector_url}};
   - **the task's text**, which does not change when the routine changes. Replace `<connector>`
     with the name of the InHouseOS connector in their account:

     > InHouseOS my agents routine. Nobody is in the chat. On the InHouseOS connector
     > (`<connector>`, the one with the os_get_skill tool), call os_get_skill("my-agents")
     > and follow the steps it returns.
3. **Only with the ok**. If your client has a tool to schedule tasks, create it yourself,
   converting the times to the time zone they ask for, and show the task's link. If not, hand
   them the text above and the times so they create a scheduled task in their account.
4. To check without waiting, they can run the task once now. After that, `routine_last_run_at`
   shows the run.

## 6. Wrap up

Sum up in three lines: the published agent (name and ref), the test action (if opened) and the
routine (already running, created, or left with them). No need for `/promote`: the agent is
already in the Playbook.
