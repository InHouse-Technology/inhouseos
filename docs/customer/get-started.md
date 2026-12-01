# Get started

You set up InHouseOS in the chat. First connect your assistant, Claude or ChatGPT, to InHouse, then ask for company setup or your own brain. The assistant guides you through the questions and opens your first daily brief in the same conversation.

## Connect your company account

Once your company has [started its managed service](https://inhouse.technology/docs/start), connect your assistant and sign in with your own account:

- **Claude:** add `https://inhouse.technology/mcp` in Claude's connector settings, or enable the InHouse connector your workspace admin has already added.
- **ChatGPT or Codex:** install the [InHouse Technology plugin](https://chatgpt.com/plugins/plugin_asdk_app_6af6eeb03f7c819189accd1003b24c6f). It is the same plugin in both; in the Codex CLI it is also under `/plugins`.

If it is not available in your workspace, ask your company admin to make it available.

Ask: "Check my InHouseOS connection and tell me which company and account I am using."

Check that both are correct before continuing. The InHouse connection does not connect your email, calendar or documents by itself. The assistant checks the source connections your company expects and explains what is missing.

## Set up the company once

If you are the first person, ask the assistant to run `setup-os`. You need company admin access to complete it. Being first does not give you that access.

The assistant asks about language, priorities, your role, expected source connections, privacy, departure rules and rituals. It shows proposed shared content for approval and saves confirmed choices. If company setup already exists, it resumes pending work.

## Set up your own brain

Every person uses `setup-brain`, including the admin.

Ask: "Run setup-brain and open my first daily brief."

The assistant checks company setup, explains [privacy](privacy.md), and creates or resumes your private brain. You confirm your role and manager. A manager you name must confirm the reporting relationship before it gives them team access.

Before reading sources, the assistant checks the connected company account, shows the proposed scope and asks you to approve it. You can exclude conversations or meetings. It then reviews the approved sources and presents proposed actions for confirmation.

For people using company accounts, a missing required source connection keeps setup pending unless the company has approved an exception. Recommended sources do not block setup. External members receive recommendations instead; their own accounts are not used to import company sources.

## Open your first brief

The assistant runs the first source review and daily brief here. It saves the daily note and records that you opened the brief. Missing sources mean limited coverage. A failed save or unavailable tracker leaves a pending step.

You can pause and ask the assistant to resume setup later. Confirmed content stays saved. Use [troubleshooting](troubleshooting.md) if a connection or setup step fails. For your next day, see [rituals](rituals.md).
