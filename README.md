# InHouseOS

InHouseOS is a management layer for a team, inside the AI assistant each person already uses: Claude or ChatGPT. Each person gets a private second brain. The team shares a tracker of actions, commitments and decisions, a Compass with the company's priorities, and a Playbook with how the company works. Daily rituals ("good morning", wrap-up, weekly review) run in the chat and follow the same procedure for everyone.

It is one server: a single container with one MCP endpoint, git repositories for the brains and the Playbook, and SQLite for the tracker.

## Two ways to run it

- **Managed:** InHouse runs and updates a dedicated machine for your company at [inhouse.technology](https://inhouse.technology).
- **Self-hosted:** you install this repository on your own server. Start with the [self-host guide](docs/self-host.md). An AI assistant helping with the installation should start with [AGENTS.md](AGENTS.md).

Both run the same code. To see where the data lives and the path a request takes, read [How InHouseOS works](docs/customer/how-it-works.md).

## Documentation

- [Self-host guide](docs/self-host.md): install, sign-in, HTTPS, backups, updates.
- [AGENTS.md](AGENTS.md): the same process as a runbook for an AI assistant or coding agent.
- [Diagnostics](docs/doctor.md): `./install.sh doctor`.
- [Server reference](server/README.md): settings, authentication and tools.
- [User guides](docs/customer/overview.md): what people do in the chat.

## Releases

Each release is one commit on `main` with a tag such as `2026.12.0`, so `main` always holds the latest release and `./install.sh --apply` updates to it. To stay on a specific release, check out its tag and use `./install.sh --apply --no-pull`.

## License

InHouseOS is source available under the [Functional Source License, Version 1.1, ALv2 Future License](LICENSE) (FSL-1.1-ALv2):

- you may use, modify and self-host it, including for your company's internal use;
- you may not offer it, or a substantially similar product, to others as a commercial product or service;
- each release becomes available under the Apache License 2.0 two years after it is published.

See [NOTICE](NOTICE) for earlier versions.

## Contributions

This repository publishes releases of InHouseOS. Pull requests are not accepted. To report a security issue, see [SECURITY.md](SECURITY.md). For other questions, write to support@inhouse.technology.
