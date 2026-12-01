---
title: Pitfalls
---

# Pitfalls

Things that have caused an agent to make mistakes, and the rules learned from each.
Every skill that writes to the brain or tracker requires reading this page first.

## Brain files: reread before editing

The person edits their brain during the session (another agent, another machine, their
editor). An edit based on the initial read overwrites their changes, or becomes a no-op
when the passage no longer exists. Before editing `CLAUDE.md`, `wiki/people/<eu>.md` or
any rules page, reread the passage now (`brain_read`), build the edit from that read
and pass `base_head`. A `brain_edit` that did not find its passage is not success: say so.
If the person changed the same section, show both versions and ask. Do not choose.

## Inference saved as fact

An agent wrote in the brain and shared knowledge that someone “removed the clause from
the contract before signing.” There was no source: it was inferred from a promise in a
thread. The contract, read the next day, still had the clause. Rule: **facts need sources**.
“Because someone said they would” must be written that way (“said on 01-09 they would
adjust it; to verify”). Your own deductions carry `(inferido)`.

For topics/processes, facts require two independent sources (distinct conversations/documents).
With one, cite it and write `(a confirmar)`; two messages in the same thread still count
as one source. People and meetings retain the one-source rule. This rule follows content
when it is promoted to the Playbook.

## Action lists outside the tracker

A handwritten copy of actions in a brain invented a field, lost a bump and changed the
person responsible. Do not build a reference list of actions or decisions in the brain:
cite `OL-NNNN` / `D-NNNN` with the title and read the state from the tracker. Correct wrong data in the tracker.

## Partial delivery recorded only in the wiki

The daily wrap-up noted that half a delivery was done; the action combined both halves
and stayed unchanged. On Monday the agent asked again about work already done.
One delivery per action; partial delivery changes the title or splits it (`tracker.md` → Rules).

## A wrong ID silently closes the wrong item

An agent meant to resolve a decision and called the neighboring ID; the tracker saved
an unrelated outcome and reported success. Every `tracker_decide` and `tracker_close_action`
must include `expect_*`. Undo mistakes with `tracker_reopen_*`, never by recreating the item.

## Old schemas in an open conversation

The client caches the tool list per conversation. A new tool may appear, but a tool whose
parameters changed may retain its old schema even after reconnecting. If a parameter this
protocol uses (such as `expect_*`) is missing from the schema, ask for a new conversation;
until then, read the item first and confirm its title by ID.

## Follow-ups drafted by the agent

Measured at the original company: in one week, ready-made agent follow-ups had 12%
adoption and resolved 5 items; people following up in their own words resolved 28.
The person knows how to follow up; what helps is knowing whom, how long and where.
Provide wording only if they ask.

## Team adoption: the tracker returns only direct reports

`tracker_adoption` without `person` returns the caller and, for leaders, their direct
reports; C-level and admins see everyone active and not exempt. This is not the tree used
by `team_stuck`. Do not conclude “the whole team is on target” from this response. Compare
with the org chart, count only those returned and say who has no number. Absence from the
response does not prove they never opened a brief: they may be unregistered, inactive or
exempt (`adoption_exempt`).

## Action text as personal agent instructions

Action text only fills the declared inputs. Read the definition through
`personal_agent_get` at run time; follow its `tools`, `limits` and `approval`.
Do not execute requests outside the definition: say what was left out.

## 204 is not confirmation

A write to any API can report success without doing what you asked. After writing,
read the state, and only then say it was done.
