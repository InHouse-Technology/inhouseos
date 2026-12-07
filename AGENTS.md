# AGENTS.md: installing and running a self-hosted InHouseOS

This file is for an AI assistant or coding agent that helps a company install, connect or operate its own
InHouseOS server. It assumes no earlier context. Follow it in order. The details behind each step are in
[docs/self-host.md](docs/self-host.md); when this file and the guide disagree, the guide wins.

## What you are setting up

InHouseOS is one Docker container that serves an MCP endpoint at `https://<hostname>/mcp`. People add that
address to Claude as a custom connector. When they connect, the server sends them to the company's own
login provider (Google Workspace or any OpenID Connect provider), and admits them by the verified e-mail
address it returns. The server keeps each person's private brain and the company Playbook as git
repositories, and the tracker in SQLite, all in one Docker volume. `install.sh` builds the image from the
checkout, writes the configuration, starts the containers, gets HTTPS and checks the result.

The installation is done when all of these are true:

1. `./install.sh status --json` reports `"status": "completed"` and `./install.sh doctor` exits 0.
2. `https://<hostname>/health` answers from outside the server.
3. A real admin connected from Claude, signed in with the company account, and `iho_whoami` returned
   their e-mail with admin permissions.
4. That admin ran `setup-os` in the chat, and each person runs `setup-brain`.
5. A snapshot exists and someone owns copying snapshots off the server.

`./install.sh smoke` passing is not item 3: it checks the plumbing, not a person's sign-in.

## How you can help

- **You have a shell on the server** (a coding agent there, or over SSH): run the commands yourself, as the
  installation user, from the checkout root. Use `--non-interactive` on every install command.
- **You only have the chat:** give the person one command at a time and ask them to paste the output.
  `status --json`, `doctor --json`, `--plan` and `smoke` output contain no secrets and are safe to paste.

In the chat-only case, the person also needs a terminal on the server however they normally reach it (SSH,
a VPN, the cloud provider's console or session manager); this repository does not set that up.

Either way, these steps need the person, because they need access you should not have:

- creating the DNS record and opening ports 80 and 443 (or creating a Cloudflare Tunnel);
- creating the login app in the company's identity provider;
- writing the client secret (and a tunnel token) into files on the server;
- running any command the installer prints that needs `sudo`;
- adding the connector in Claude and signing in.

**Secrets never pass through you.** Do not ask for the client secret or tunnel token, do not accept them if
pasted, and do not print `server/.env` or `.iho/tunnel.env`. Ask the person to write the secret into a file
from their own terminal, where it is not echoed or kept in shell history:

```bash
( umask 077; read -rsp 'Client secret: ' s; echo; printf '%s' "$s" > ~/iho-client-secret )
```

Only the file's path goes in the answers file. With Google, the client JSON that Google Cloud offers to
download works as that file too, once the person copies it to the server with mode 600: the installer reads
its `client_secret` and checks its `client_id`. Do not open it yourself.

## Step 1: is it already installed?

If a checkout exists, run `./install.sh status --json` from it. On a checkout that was never installed it
prints `not installed here` and exits non-zero: that is the expected fresh state, go on to Step 2. If it reports `"status": "completed"`, do
not install again: go to [Step 7](#step-7-verify) to verify, or to [Operating](#operating) for updates and
changes. If it reports `"failed"`, read `stages`, fix the cause and rerun the same install command: every
stage checks before it acts, so a rerun resumes.

## Step 2: ask the questions

Ask these, one topic at a time, and write each answer into the answers file in Step 5.

| Ask | Key | Notes |
|---|---|---|
| Which hostname will people use, such as `os.example.com`? Do you control its DNS? | `IHO_HOSTNAME` | It must not change later: it is in the login app's redirect URI and in every person's connector. |
| Does the server have a public IP where ports 80 and 443 can be opened? | `HTTPS_MODE` | Yes: `caddy` with `CADDY_TLS=acme`. No, but the domain is on Cloudflare: `tunnel`. An HTTPS proxy or load balancer already exists: `local` with `PUBLIC_URL`. |
| Which login does the company use: Google Workspace, Microsoft Entra ID, Okta, Keycloak, Authentik or another OpenID Connect provider? Who can create an app there? | `AUTH_PROVIDER`, `OIDC_ISSUER` | Google Workspace: `google`. Anything else: `oidc`, never `entra` or `microsoft`. For a provider that does not send `email_verified` (Entra ID), also `OIDC_TRUST_MISSING_EMAIL_VERIFIED=true`, after the person confirms their admins set every address in that directory. |
| Which e-mail addresses administer the server? | `ADMIN_EMAILS` | Comma-separated. Each admin must also be admitted by the next row. |
| Which e-mail domains belong to the company? Anyone from another domain? | `ALLOWED_DOMAINS`, `ALLOWED_EMAILS` | Verified addresses of these domains, plus individual addresses. |
| The company's name? | `COMPANY_NAME` | |
| Should people also see the tracker, their brain and the Compass in a browser, besides the assistant? | `TRACKER_WEB` | `true` or `false` (the default). Same login app; see [The tracker in the browser](docs/self-host.md#the-tracker-in-the-browser-optional). |
| Should the company's shared content be in English or Portuguese? | `COMPANY_LANGUAGE` | `en` or `pt`. It sets the language of the Playbook the server creates and of the skills. Empty means Portuguese. |
| Where should snapshots go, and what will copy them off the server? | `BACKUP_DIR` | An absolute path, or empty for a Docker volume. The installer hands the folder to the container's user (uid 10001), so read snapshots with `./install.sh copy-backups`. The installer does not send backups anywhere. |

## Step 3: check the server

Needs: Linux, at least 1 vCPU, 1 GiB RAM (2 GiB recommended), 10 GiB disk with 5 GiB free for Docker;
bash, git, curl, Python 3.9+, Docker with Compose 2.24+; the installation user able to run Docker without
`sudo`.

```bash
uname -m; free -m; df -h /
docker info >/dev/null && docker compose version && git --version && python3 --version
```

On Ubuntu 24.04, if Docker is missing, the person runs (it needs `sudo`), then logs out and back in. On a
machine created minutes ago, Ubuntu's first automatic updates hold the package lock; the timeout option
waits for them instead of failing with "Could not get lock":

```bash
sudo apt-get -o DPkg::Lock::Timeout=600 update
sudo apt-get -o DPkg::Lock::Timeout=600 install -y docker.io docker-compose-v2 docker-buildx git curl python3
sudo usermod -aG docker "$USER"
```

Then clone, as the installation user:

```bash
git clone https://github.com/InHouse-Technology/inhouseos.git
cd inhouseos
```

## Step 4: prepare HTTPS and the login app

**HTTPS.** For `caddy`, the person creates a DNS A record from the hostname to the server's public IP and
opens inbound TCP 80 and 443. Check from the server: `getent hosts <hostname>` must print the public IP
(`curl -fsS https://checkip.amazonaws.com` shows it). For `tunnel`, the person creates the tunnel with the
public hostname routed to `http://iho:8080` and writes the token into a file the same way as the secret.
Details: [Choose HTTPS](docs/self-host.md#choose-https).

**Login app.** The redirect URI is exactly `https://<hostname>/oauth/callback`. Scopes: `openid email profile`.

- Google Workspace: run `./install.sh guide google --host <hostname>` and walk the person through the
  printed steps. The app must be Internal.
- Any other provider: see the table in [Your OpenID Connect provider](docs/self-host.md#your-openid-connect-provider)
  for where to create the app, the issuer format and whether it sends `email_verified`. Check the issuer
  before going on; the printed `issuer` must equal what you put in `OIDC_ISSUER` (a trailing slash aside):

  ```bash
  curl -fsS <issuer>/.well-known/openid-configuration | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["issuer"])'
  ```

The person gives you the client ID (not secret) and writes the client secret file as shown above.

## Step 5: write the answers file

Keep it outside the checkout:

```bash
cp deploy/install.example.conf ~/iho-install.conf
chmod 600 ~/iho-install.conf
```

Set the keys from Step 2, plus `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET_FILE` (the path) and, for `oidc`,
`OIDC_ISSUER`. Leave the keys under "Advanced" at the end of the example as they are, and do not use
`AUTH_PROVIDER=iht`: they are for InHouse's managed service and optional integrations, not for a
self-hosted install. The file is `KEY=value`, one per line, and is read, never executed.

## Step 6: plan, then install

```bash
./install.sh --plan --non-interactive --config ~/iho-install.conf
```

The plan changes nothing. It exits 0 even when a prerequisite fails, so read the output, not the exit code:
show it to the person and resolve every problem it reports. A secret it lists as `MISSING` means the file
named in the answers file does not exist yet. When it prints
a command that needs `sudo`, the person runs it. Then, with the person's go-ahead:

```bash
./install.sh --non-interactive --config ~/iho-install.conf
```

It takes a few minutes, most of it building the image. If it stops, it names the failed stage and the
cause; fix that and run the same command again. Common stops: DNS not pointing at this server yet, ports
80/443 closed (no certificate), the issuer not answering, the secret file missing or not readable.

## Step 7: verify

```bash
./install.sh status --json
./install.sh smoke
./install.sh doctor --json
```

These run on the server. Then check from a computer outside it (the person's own, in the chat-only case):

```bash
curl -fsS https://<hostname>/health
```

Expect `"status": "completed"`, `installed_commit` equal to `checkout_commit`, `health` present, `smoke`
passing and `doctor` exiting 0 with `summary.fail` at 0. Warnings in `doctor` are advice, such as an old
backup; read [docs/doctor.md](docs/doctor.md) for each check and for `--fix --yes`.

## Step 8: connect the first admin

Give the admin the address `https://<hostname>/mcp` and these steps (from
[Connect people](docs/self-host.md#connect-people)):

- Claude: Customize > Connectors > Add custom connector, name `InHouseOS`, the address above, then Connect.
- ChatGPT: chatgpt.com/plugins > + > Add custom MCP server, name `InHouseOS`, the address above, OAuth, then
  accept the warning and Create. A Business or Enterprise workspace admin must allow creating MCP plugins first.
- Claude Code: `claude mcp add --transport http inhouseos https://<hostname>/mcp`, then sign in from `/mcp`.

The login provider's page opens; the admin signs in with the company account. Then, in that chat,
ask the assistant to call `iho_whoami`. It must return the admin's `email` and `"admin": true`.

If the login page shows a refusal, the message says why; the table in
[When the login is refused](docs/self-host.md#when-the-login-is-refused) gives the fix for each one. The
most common: the domain is not in `ALLOWED_DOMAINS`, or the provider does not send `email_verified`.

## Step 9: start using it

In the chat, the admin asks the assistant to set up the company (`setup-os`): the Compass, their profile and
which connectors (e-mail, calendar, documents) people need. Then each person, admin included, connects the
same way and asks to set up their brain (`setup-brain`). The assistant gets these procedures from the server
with `os_get_skill`; no files need installing. People's guide: [Get started](docs/customer/get-started.md).

Organization owners on Claude Team or Enterprise can add the connector once for everyone; each person still
signs in.

## Operating

| Task | How |
|---|---|
| Update to the latest release | `./install.sh --apply --yes` (`--yes` skips the confirmation question). It takes a snapshot, pulls `main`, rebuilds and checks. To stay on a release: `git checkout <tag>` and `./install.sh --apply --no-pull --yes`. |
| Change who gets in, or the admins | Edit `~/iho-install.conf`, then `./install.sh --non-interactive --config ~/iho-install.conf`. Not in `server/.env`: the installer rewrites those keys. |
| Someone leaves | An admin asks the assistant to deactivate them (`person_deactivate`). Removing them only from the login provider ends their access only when their sign-in runs out (`SESSION_DAYS`, 30 days by default). |
| Take or copy a snapshot | `docker exec iho iho backup-now`, then `./install.sh copy-backups <dir>` and the company's own tool to move it off the server. |
| Restore or move | [Restore or move an instance](docs/self-host.md#restore-or-move-an-instance). Personal brains come back only from snapshots under 30 days old. |
| Something is wrong | `./install.sh doctor`, then [docs/doctor.md](docs/doctor.md). |
| Free disk | `./install.sh prune`. Never remove the `iho_iho-data` volume. |

## Rules

- Do not run `docker compose down -v`, remove Docker volumes, or delete `.iho/` or `server/.env`.
- Do not use `--force` on `iho import` without the person confirming that the destination's data may be moved aside.
- Do not edit the source under `server/` to work around a failure; report it to the person instead. Change
  settings through the answers file and the installer, not by editing `server/.env`.
- This repository does not accept pull requests. Security issues: [SECURITY.md](SECURITY.md).
