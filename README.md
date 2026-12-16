# InHouseOS

[Open source under AGPL v3](LICENSE) · [Self-hosting guide](docs/self-host.md) · [Managed hosting](https://inhouse.technology/pricing)

InHouseOS is a management layer for a team, inside the AI assistant each person already uses: Claude or ChatGPT. Each person gets a private second brain. The team shares a tracker of actions, commitments and decisions, a Compass with the company's priorities, and a Playbook with how the company works. Daily rituals ("good morning", wrap-up, weekly review) run in the chat and follow the same procedure for everyone.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/good-morning-dark.gif">
    <img src="docs/img/good-morning-light.gif" width="960" alt="A morning at a fictional company. Ana, Bruno and Carla say &quot;good morning&quot; in Claude or ChatGPT, each to their own private brain. Ana's request reaches Bruno's brief through the tracker and he closes it; Carla decides the discount by the Compass; Ana's AI then reads both results from the tracker.">
  </picture>
</p>
<p align="center"><sub>A fictional company, as on <a href="https://inhouse.technology/#bomdia">inhouse.technology</a>.</sub></p>

It is one server: a single container with one MCP endpoint, git repositories for the brains and the Playbook, and SQLite for the tracker.

## Two ways to run it

- **Managed:** InHouse runs and updates a dedicated machine for your company at [inhouse.technology](https://inhouse.technology). People connect from Claude, or from ChatGPT and Codex through the InHouse Technology plugin.
- **Self-hosted:** you install this repository on your own server. People connect from Claude (claude.ai, Cowork, Claude Code) with a custom connector pointing at your server; the [self-host guide](docs/self-host.md) lists the assistants this release supports. Start with that guide. An AI assistant helping with the installation should start with [AGENTS.md](AGENTS.md).

Both use the InHouseOS core. To see where the data lives and the path a request takes, read [How InHouseOS works](docs/customer/how-it-works.md).

## Documentation

- [Self-host guide](docs/self-host.md): install, sign-in, HTTPS, backups, updates.
- [AGENTS.md](AGENTS.md): the same process as a runbook for an AI assistant or coding agent.
- [Diagnostics](docs/doctor.md): `./install.sh doctor`.
- [Server reference](server/README.md): settings, authentication and tools.
- [User guides](docs/customer/overview.md): what people do in the chat.

## Releases

Each release is one commit on `main` with a tag such as `2026.12.0`. Documentation may change between releases. `./install.sh --apply` updates to the latest commit on `main`. To stay on a specific release, check out its tag and use `./install.sh --apply --no-pull`.

## License

The InHouseOS core in this repository is open source under the [GNU Affero General Public License v3 only](LICENSE) (AGPL-3.0-only). You can use, modify, redistribute and host it commercially under that license.

If you modify InHouseOS and people interact with it over a network, prominently offer every such user free access to the corresponding source of your version. See [how to provide source](docs/self-host.md#source-code) and section 13 of the license.

InHouse operates a paid managed service. The hosting platform and InHouseCloud are separate from this release. The license grants no rights to the InHouse trademarks. See [NOTICE](NOTICE) for earlier releases and their licenses.

[Trademark use / Uso das marcas](TRADEMARKS.md)

## Contributions

This repository publishes releases of InHouseOS; development happens elsewhere, so pull requests are not accepted.

- **Bugs:** open an [issue](https://github.com/InHouse-Technology/inhouseos/issues/new/choose), with the release tag and `./install.sh doctor --json`.
- **Questions and ideas:** start a [discussion](https://github.com/InHouse-Technology/inhouseos/discussions).
- **Security issues:** report them privately, as [SECURITY.md](SECURITY.md) explains; never in an issue or a discussion.
