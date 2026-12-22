# Your private second brain

Your second brain keeps the context you want your assistant to remember about your work. You read and maintain it through the chat. The service allows only your account to read your personal brain; a company admin role does not grant access to it.

## Choose what the assistant reads

Ask: "Review the work conversations I approve from the past week. Show me what you would save."

The assistant checks the source account and asks you to confirm the scope before reading. Your company's policy says which source connections are required or recommended. You can state exclusions and review missing coverage.

The assistant separates useful context from requests, promises and decisions. Notes about people, projects, meetings and topics belong in your brain. Actions and pending decisions belong in the [tracker](tracker.md), so they can be followed under its visibility rules.

## Notes only with your agreement

During setup, the assistant tells you what it could note on its own: short session notes from your work conversations, the short summary of how you work and the pages the rituals write (meeting notes and their copy, your daily and weekly pages, your connector status page and the rituals' log lines). Then it asks whether you agree. If you agree, those notes are saved without asking each time, and the assistant says in one line what it noted. If you never answer, nothing is saved unless you say yes when the assistant asks first. If you say no, the assistant does not keep offering in your conversations: it notes something only when you ask, and the rituals still show what they would save and wait for your OK. If you did not answer during setup, the first daily brief after it asks once more; after that, no ritual asks again. Pages about people, projects and topics, and anything in the tracker, always wait for your OK.

You can change your choice at any time. Ask: "Stop noting things on your own" or "You can note things on your own." The assistant records it with `brain_set_autosave`.

## How you like to work, in one place

Your choices live in one place in your brain, `wiki/me/`: whether notes are saved on their own, what the assistant may do for you without asking (for example, preparing an email reply or chasing a colleague's deadline: by default it prepares and asks for your OK), the tone you write in for each audience and your preferences for the rituals. Tell the assistant ("from now on, you can chase my team's deadlines on your own", "with clients I write formally") and it records the change with the reason; each change is kept in your brain's history. Money, messages outside the company, deleting data, decisions that affect other people and sensitive data always wait for your OK. Write anything else about how you work in your own words in `wiki/me/about.md`.

## Check and correct what is saved

The assistant keeps sources with its notes. It marks uncertain statements and distinguishes deductions from facts. For topics and processes, the writing rules require two independent sources to confirm a claim. A single source remains marked for confirmation.

Ask: "Show me what you saved about this project and which sources support it."

You can ask the assistant to correct a note or check the evidence. Corrections preserve earlier context. A correction is not an erasure of earlier versions.


## Share only an approved item

Your brain is separate from the [Playbook](playbook.md). A source review does not automatically publish your notes there. Promotion prepares a specific shareable item for your approval. Sensitive content stays private under the sharing procedure.

The service's access rules do not hide stored data from infrastructure operators, nor what the assistant reads from its provider (Anthropic for Claude, OpenAI for ChatGPT). Read [privacy](privacy.md) for those limits.
