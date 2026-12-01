# How InHouseOS works

This page shows the machinery: where your company's data lives, the path a request takes, and what crosses from private to shared. None of it depends on InHouse reading your company's content.

## Where your data lives

![Your assistant reads your sources directly with your own login. The one InHouse connector reaches inhouse.technology, which passes each request on to your company's own machine on AWS. One InHouseOS container there checks who is asking and keeps second brains, the Playbook with the Compass, and the tracker. Backups are copied to S3.](img/how-it-works-architecture.svg)

- **Your sources stay between your assistant and the source.** Email, chat, calendar and documents are read through connectors you add to Claude or ChatGPT, with your own login. Those reads do not pass through InHouse. Your assistant's provider, Anthropic or OpenAI, processes what it reads.
- **One InHouse connector.** It reaches inhouse.technology, which signs you in and passes each request to your company's machine with your identity attached. It passes content on and does not store it.
- **One machine per company.** It runs on AWS in us-east-1, with an encrypted disk and no inbound ports open: requests arrive through a Cloudflare tunnel. Inside, one InHouseOS container checks who is asking on every call and keeps three stores: a private git repository per person for second brains, a company git repository for the Playbook and the Compass, and the tracker.
- **InHouse's team has no SSH.** It reaches the machine only through AWS Systems Manager. Each session or command is read from AWS's own log (CloudTrail) and shown in your company's console, under Hosting, for one year. Automatic routines, such as backups, updates and diagnostics, are not in that log.
- **Backups leave the machine.** Snapshots are copied to S3, encrypted at rest.

## Who can read what

| | You | Your teammates | Company admins |
|---|---|---|---|
| Your second brain | Read and write | No | No, and not in the company export |
| Tracker items | Items you asked for, own, created or share a project with | The same rule for them; your confirmed manager sees your items | Tracker admins and C-level see all items |
| Playbook | Read; write with permission | Read; write with permission | Read and write |
| Compass | Read | Read | Admins, C-level and named editors publish |

The service's access rules apply to people using the service. They do not encrypt stored data against InHouse's infrastructure operators, which is why their access is logged and shown to you. See [privacy](privacy.md) for the full limits and the [tracker](tracker.md) for its visibility rules.

## One request, end to end

![You ask for the morning brief. The assistant fetches the ritual, the Compass and your tracker digest as you, and gets back only what you may see. You approve which account and sources it reads, and it reads them directly. It shows your day ranked by the Compass and writes tracker items and your daily note only after you confirm. Messages stay drafts for you to send.](img/how-it-works-request.svg)

The ritual's instructions come from your company's machine, so every assistant follows the same procedure and nothing has to be installed on your computer. Each read returns only what your account may see. Each write is recorded as you, after you confirm it. The assistant does not send messages on its own: it drafts them, and you send them.

Ask: "Good morning. Before reading anything, tell me which account and sources you will use."

## What crosses from private to shared

![Approved sources are saved in your private second brain: raw sources as read, and the notes your assistant keeps from them. Only actions and decisions you confirm cross to the tracker. Only single items you approve are promoted to the Playbook, and sensitive material never crosses.](img/how-it-works-boundaries.svg)

Your second brain keeps sources as they were read and the notes made from them, each note citing its sources. Two paths lead out of it:

- **To the tracker:** actions and decisions, each confirmed by you, with a short title and a context that explains why. Use neutral titles for sensitive work and leave the details out of the context; they stay in your brain.
- **To the [Playbook](playbook.md):** one item at a time, by promotion, with your approval. A new standing rule also needs the consent of the person who decided it. HR, pay, health, personal life and one-to-one conversations are excluded by the procedure.

Nothing else leaves your second brain. A source review does not publish anything by itself.

Ask: "Show me what you would share from this week, and what stays private."
