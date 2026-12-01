# Privacy and sharing

Your personal brain is private through the InHouseOS service. The server checks who is asking before returning brain content. Company admins and owners cannot read or download another person's personal brain through these tools. The company data export excludes personal brains and their history, including deactivated people's brains; each person downloads their own while authorized. Unclassified brains are excluded as well. Shared tracker items and approved Playbook pages follow different visibility rules.

## Understand the boundary

Ask: "Explain what stays private and what my company can see before we read any sources."

The access rules protect against other service users. They do not encrypt stored data against InHouse's infrastructure operators, who can have technical access to storage and backups. Your assistant's provider, Anthropic for Claude or OpenAI for ChatGPT, processes the information the assistant reads. Information already copied or included in a conversation cannot be taken back by revoking service access.

The skills require the assistant to check that a source account belongs to the right company and ask you to approve the reading scope. InHouseOS does not intercept reads made by separate source connectors. Tell the assistant what to exclude before approving a source review.

## Control what is shared

[Tracker](tracker.md) titles, context, notes and decisions are shared under its visibility rules. Use neutral titles for sensitive work and keep sensitive details out of the context, in your private brain.

[Promotion](playbook.md) requires approval of a specific item. Decisions need the decider's consent. The skills prohibit promoting sensitive content such as HR, pay, health, personal life and one-to-one conversations. These are workflow rules; publication permission alone does not check the meaning of every sentence.

## Know the limits of redaction

For source records, the server can replace supported patterns for Brazilian taxpayer IDs, Brazilian phone numbers, payment cards and personal email addresses according to company policy. This reduces copies of some identifiers. It does not detect all personal data, names, addresses or sensitive meaning. Notes are outside the default source-record redaction scope, and earlier versions are not erased by a new redacted write.

Do not put passwords or tokens in the brain or paste them into setup. Use the managed sign-in and approved source connections.

## Company search gaps

When enabled, eligible Playbook searches with no results are counted by week and search term. The record includes safe search options, but no caller identity or exact time. Human admins can review the gaps. Searches with results and searches of personal brains are not recorded there.

Sensitive-theme and identifier filters discard detected queries. They are pattern checks: names or disguised sensitive wording can escape. Do not search private matters here.

The default retention setting is 183 days, with expiry by week. Cleanup happens during later logging or admin reads; it is not a timed deletion guarantee. Separate operator backups can retain copies. InHouse can disable logging; disabling does not erase existing records.

Ask: "Show my company's confirmed privacy and departure policy."

See [leaving](leaving.md) for export, deactivation and removal requests. A policy recorded during setup does not itself delete data or run a retention job.
