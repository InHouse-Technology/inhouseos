# Security Policy

## Reporting a vulnerability

Report it privately, through GitHub: on this repository, **Security > Report a vulnerability** (a private security advisory). Only the maintainers see it, and the discussion, the fix and the credit stay in that advisory until it is published. If you cannot use GitHub, write to support@inhouse.technology with "security" in the subject.

Please do not open a public issue or discussion for a vulnerability, and do not test against an installation that is not yours, including the managed service at inhouse.technology.

What helps: the release tag of the checkout that installed it, `./install.sh status` output, the steps to reproduce on a clean server, and what an attacker gains. Strip passwords, tokens, keys, real domains and IP addresses from anything you attach.

## What to expect

InHouseOS is maintained by a small team:

- an acknowledgement within **5 working days**;
- a first assessment (in scope or not, how severe) within **15 working days**;
- a fix or a documented mitigation as soon as we have one, usually within 90 days for anything serious; if it will take longer, we say so in the advisory, and why;
- credit in the advisory and in the release notes, if you want it.

There is no bug bounty.

## Scope

In scope, in this repository:

- **The server** (`server/`): sign-in and token checks, the authorization of brains, the Playbook and the tracker, and anything that lets one person read or change what they should not.
- **The installer** (`install.sh`, `scripts/doctor.py`, `deploy/`): a secret printed, logged or written with a loose file mode; a configuration value that reaches a shell; a default that exposes the server.

Out of scope: vulnerabilities in the projects InHouseOS runs on (Python and its packages, Docker, Caddy, cloudflared, your login provider): report those to them, and tell us if our configuration makes one worse. Also out of scope: an installation whose admin turned a protection off, social engineering, and anything that already needs root on the server.

## The security model, in short

- **One person, one private brain.** The server checks who is asking on every call; a company admin role does not grant access to another person's brain.
- **Writes are attributed.** Every tracker and Playbook change is recorded under the identity of the person who made it.
- **Credentials stay on the server.** The installer writes them to `server/.env` with mode 0600 and never prints them.

See [How InHouseOS works](docs/customer/how-it-works.md) and [privacy](docs/customer/privacy.md) for the details and the limits.
