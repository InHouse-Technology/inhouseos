# Get started

You set up InHouseOS in the chat. First connect your assistant to your company's InHouseOS, then ask for company setup or your own brain. The assistant guides you through the questions and opens your first daily brief in the same conversation.

## Connect your company account


Your company runs InHouseOS on its own server. Ask your admin for its address: it ends in `/mcp`, such as `https://os.example.com/mcp`.

- **Claude:** in the connector settings (Customize > Connectors), add a custom connector with that address, then select **Connect**. On Claude Team or Enterprise, your admin can add the connector for the whole organization; then you only select **Connect**.
- **Sign in** on your company's login page, with your company account. You return to Claude when it is done.

If the login page refuses you, send the message it shows to your admin.

Ask: "Check my InHouseOS connection and tell me which company and account I am using."

Check that both are correct before continuing. The InHouseOS connection does not connect your email, calendar or documents by itself. The assistant checks the source connections your company expects and explains what is missing.

## Set up the company once

If you are the first person, ask the assistant to run `setup-os`. You need company admin access to complete it. Being first does not give you that access.

The assistant asks only for the period and the one or two priorities of the [Compass](compass.md), your title and manager, and which tools the team uses for email, calendar and chat. Everything else starts from defaults: you see the whole draft before anything is saved, and you can change any of it later. If company setup already exists, it resumes pending work.

## Set up your own brain

Every person uses `setup-brain`, including the admin.

Ask: "Run setup-brain and open my first daily brief."

The assistant checks company setup, explains [privacy](privacy.md), and creates or resumes your private brain. You confirm your role and manager. A manager you name must confirm the reporting relationship before it gives them team access.

Before reading sources, the assistant checks the connected company account, shows the proposed scope and asks you to approve it. You can exclude conversations or meetings. It then reviews the approved sources and presents proposed actions for confirmation.

For people using company accounts, a missing required source connection keeps setup pending unless the company has approved an exception. Recommended sources do not block setup. External members receive recommendations instead; their own accounts are not used to import company sources.

## Open your first brief

The assistant runs the first source review and daily brief here. It saves the daily note and records that you opened the brief. Missing sources mean limited coverage. A failed save or unavailable tracker leaves a pending step.

You can pause and ask the assistant to resume setup later. Confirmed content stays saved. Use [troubleshooting](troubleshooting.md) if a connection or setup step fails. For your next day, see [rituals](rituals.md).
