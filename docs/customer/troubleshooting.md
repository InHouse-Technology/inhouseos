# Connection and setup help

You can resolve many connection and setup problems by asking your assistant to check the current account, available tools and pending setup steps. When a problem needs company permission or service repair, involve your admin or InHouse.

## Your assistant cannot find InHouseOS

In Claude, check that the InHouse connector is enabled in this conversation. In ChatGPT or Codex, check that the InHouse Technology plugin is installed and enabled. Reconnect and sign in with the company account you intend to use. A new conversation may be needed to refresh the available tools. If your workspace does not show the connector or plugin, ask your company admin to make it available.

Ask: "Check whether InHouseOS tools are available and confirm my company and signed-in account."

If the connection still fails, contact InHouse with the error text and which step failed. Do not include passwords, access tokens or private source content.

## Setup is incomplete

Ask: "Resume my setup. Tell me what is saved, what is pending and who can resolve it."

If company setup is missing, an admin needs to complete `setup-os`. Your personal setup cannot invent company policies. If you lack the needed permission, ask your admin to confirm your access.

For a missing source connection, follow the activation help the assistant gives from company policy. Connect your own company account. A connected source with a different or unverifiable company domain stays blocked. Ask your admin about a policy exception if the requirement does not fit your role.

A required connection can leave setup pending while the assistant finishes the accessible steps. Recommended sources only reduce coverage. Resume `setup-brain` after resolving the gap.

## A save or tracker request fails

Ask the assistant to reread the latest state and retry a conflicting save. It should preserve changes someone else made. If the tracker is unavailable, the assistant can continue with limited coverage and save approved changes for retry in your private daily note.

Do not treat a failed save or a partial brief as completed setup. Contact InHouse if reconnecting and resuming do not resolve tool errors, repeated save failures or an unavailable tracker. Review [get started](get-started.md) for the completion steps.
