# Self-host InHouseOS

Run one InHouseOS instance for your company on a Linux server you administer. It includes the tracker, the shared Playbook, each person's private brain, company Compass, skills and an MCP endpoint. This open source release uses the [GNU AGPL v3 only](../LICENSE).

A managed option is available at https://inhouse.technology, where InHouse runs and updates it.

With self-hosting, your company operates the server, sign-in, HTTPS, updates and backups.

An AI assistant can carry out this guide with you. Point it at [AGENTS.md](../AGENTS.md) at the root of the repository: the same process as a runbook, with the questions to ask, the steps only a person can do and the checks that prove each step.

## Source code

For an unmodified checkout from the official public repository, the installer links to the exact commit on GitHub. Find the link on the server home page or ask your assistant for the `source_url` returned by `iho_whoami`.

If you modify the server, offer its corresponding source free of charge to every remote user, including the scripts needed to build and install it. Set `IHO_SOURCE_URL` in `server/.env` to an HTTPS link to that specific source tree or archive and run `./install.sh --apply`. Update it with each build. For a fork, archive or manual installation, supply the link yourself. Keep credentials, company data and backups out of the archive. Verify the link as a regular user and make it prominent in any custom interface. See section 13 of the license.

## What you need

- A Linux host with at least 1 vCPU, 1 GiB RAM (2 GiB recommended), 10 GiB disk and 5 GiB free for Docker. Allow more space for company data and backups.
- Bash, git, curl, Python 3.9 or later, Docker and Docker Compose 2.24 or later. Your installation user must be able to run `docker info` and `docker compose version`.
- For rootless Docker, enable linger so the service survives logout and reboot. The installer reports required host changes, including permission to bind ports 80/443 when using Caddy.
- Outbound access to download images, reach your sign-in provider and obtain HTTPS. Choose a hostname you control, such as `os.example.com`.
- Permission to create a login app in your company's OpenID Connect provider, such as Google Workspace, Microsoft Entra ID, Okta, Keycloak or Authentik.
- A backup destination and a separate way to copy snapshots off the server.

### Prepare the server

On Ubuntu 24.04, the packages from the distribution meet these versions (Docker 29, Compose 2.40, Python 3.12). This was tested on a 1 GiB ARM machine:

```bash
sudo apt-get -o DPkg::Lock::Timeout=600 update
sudo apt-get -o DPkg::Lock::Timeout=600 install -y docker.io docker-compose-v2 docker-buildx git curl python3
sudo usermod -aG docker "$USER"
```

On a machine that was just created, Ubuntu spends its first minutes installing updates and holds the package lock; `DPkg::Lock::Timeout` waits for it instead of failing with "Could not get lock". `docker-buildx` lets Docker build with BuildKit; without it the build still works, with a warning about the legacy builder.

Log out and back in so the `docker` group applies, then check that `docker info` and `docker compose version` work without `sudo`. On other distributions, install Docker Engine and the Compose plugin from Docker's documentation.

## Install

Clone the public InHouseOS repository onto the server, as the installation user (not root), and run every command below from its root directory:

```bash
git clone https://github.com/InHouse-Technology/inhouseos.git
cd inhouseos
```

You can run `./install.sh` to answer questions at a terminal. For repeatable answers, copy the [example configuration](../deploy/install.example.conf) to a private file outside the checkout:

```bash
cp deploy/install.example.conf ~/iho-install.conf
chmod 600 ~/iho-install.conf
```

Edit that file before installing. This example uses Google Workspace and Caddy:

```ini
IHO_HOSTNAME=os.example.com
HTTPS_MODE=caddy
CADDY_TLS=acme
AUTH_PROVIDER=google
OIDC_CLIENT_ID=your-client-id.apps.googleusercontent.com
OIDC_CLIENT_SECRET_FILE=/home/ubuntu/iho-client-secret
ADMIN_EMAILS=admin@example.com
ALLOWED_DOMAINS=example.com
ALLOWED_EMAILS=
COMPANY_NAME=Example
COMPANY_LANGUAGE=en
BACKUP_DIR=/home/ubuntu/iho-backups
```

Replace the hostname, account, client ID and paths. `COMPANY_LANGUAGE` is `en` or `pt`: the language of the Playbook the server creates and of the skills it serves. Without it, the company starts in Portuguese. Adjust `/home/ubuntu` to your installation user's home. Choose sign-in and HTTPS using the sections below before continuing.

Write the client secret into a private file on the server and set its mode to 600. Use only the file path in `OIDC_CLIENT_SECRET_FILE`. With Google, the client JSON that Google Cloud offers to download after creating the client works as that file too: copy it to the server, `chmod 600` it, and the installer takes its `client_secret` after checking its `client_id` matches `OIDC_CLIENT_ID`. The interactive installer also accepts secrets through hidden prompts. Never put secrets in chat or the answers file. The same rule applies to a tunnel token.

Preview the plan, resolve any reported prerequisites, then install:

```bash
./install.sh --plan --config ~/iho-install.conf
./install.sh --config ~/iho-install.conf
```

The plan does not install anything, and it exits 0 even when a prerequisite fails: read its output. Installation shows the plan and asks before proceeding. If a stage fails, fix the reported cause and repeat the installation command; it resumes from what exists.

Without a terminal, as when an AI agent runs the commands, add `--non-interactive`: the installer then asks nothing, stops with a message on anything missing and installs without the confirmation question. When the machine needs a change that requires root, such as adding the user to the `docker` group, the installer stops and prints the command instead of running it.

```bash
./install.sh --plan --non-interactive --config ~/iho-install.conf
./install.sh --non-interactive --config ~/iho-install.conf
```

The installer builds the server image from the checkout. Company data lives in the Docker volume `iho_iho-data`, mounted at `/data`. Configuration and state live in `server/.env` and `.iho/`; the server environment contains secrets and is mode 600.

## Choose sign-in

Claude's remote connector signs in with OAuth. The InHouseOS server is that OAuth server: when someone connects, it sends them to your company's login provider and admits them by the e-mail address the provider returns. Any standard OpenID Connect provider can be used (the requirements are below); Google Workspace has a shortcut. Register the exact callback `https://os.example.com/oauth/callback`, replacing the hostname with yours.

`ADMIN_EMAILS` names the instance admins. `ALLOWED_DOMAINS` admits verified email addresses from those domains; `ALLOWED_EMAILS` adds individual addresses from other domains. Lists are comma-separated. Every admin must also be admitted by one of these lists. The login provider's audience restrictions still apply.

### Your OpenID Connect provider

Use `AUTH_PROVIDER=oidc` for Microsoft Entra ID, Okta, Keycloak, Authentik or any other provider with discovery. Create a confidential web client with scopes `openid email profile`, then set:

```ini
AUTH_PROVIDER=oidc
OIDC_ISSUER=https://login.example.com
OIDC_CLIENT_ID=your-client-id
OIDC_CLIENT_SECRET_FILE=/home/ubuntu/iho-client-secret
```

Use the provider's HTTPS issuer URL. Its `/.well-known/openid-configuration` endpoint must answer, and the `issuer` it returns must be the same URL. Keep the admin and admission lists configured. See [server settings and authentication](../server/README.md#settings) for details.

Check the issuer before installing:

```bash
curl -fsS https://login.example.com/.well-known/openid-configuration | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["issuer"]); print(d["userinfo_endpoint"])'
```

Where common providers keep the login app and the issuer. Menu names change between versions; the redirect URI, the scopes and the issuer are what matter. Google Workspace and Authentik are tested with this release; Entra ID, Okta and Keycloak follow the same standard but have not been tested yet.

What the server needs from any provider: discovery with a `token_endpoint` and a `userinfo_endpoint`; the client secret sent in the token request body (`client_secret_post`), so a login app that allows only HTTP Basic client authentication refuses the login; and `email` and `email_verified` in the userinfo response.

| Provider | Create the login app | `OIDC_ISSUER` | `email_verified` |
|---|---|---|---|
| Microsoft Entra ID | Entra admin center > App registrations > New registration, accounts in this directory only, redirect URI of platform Web. Create the secret in Certificates & secrets. | `https://login.microsoftonline.com/<tenant-id>/v2.0` | Not sent. Set the trust setting below. People need an e-mail address on their Entra account. |
| Okta | Applications > Create App Integration > OIDC > Web Application, with the redirect URI as sign-in redirect. Assign the people or groups who may sign in. | `https://<your-org>.okta.com` | Sent. |
| Keycloak | The realm's Clients > Create client, OpenID Connect, client authentication on, the redirect URI as valid redirect URI. The secret is on the Credentials tab. | `https://<keycloak-host>/realms/<realm>` | Sent from each user's Email verified switch, which is off for users created by an admin. Turn it on for each person; the trust setting below does not help, because Keycloak then sends `false`. |
| Authentik | Applications > Create with provider, OAuth2/OpenID provider, confidential client, the redirect URI as strict redirect URI. | `https://<authentik-host>/application/o/<application-slug>/` | Comes from the `email` scope mapping. Test one login; if it is refused as not verified, make that mapping return `true` for addresses your admins manage. |

The provider must send `email_verified: true`; a login without it is refused. If your provider does not send the claim at all and every address in its directory is set by your admins, add `OIDC_TRUST_MISSING_EMAIL_VERIFIED=true` to your answers file before installing (or install again with it). An explicit `email_verified: false` is always refused.

### Google Workspace

Use `AUTH_PROVIDER=google`. Create an internal OAuth web application for your Workspace. The installer prints the app setup steps and callback:

```bash
./install.sh guide google --host os.example.com
```

Put the client ID in `OIDC_CLIENT_ID` and the secret-file path in `OIDC_CLIENT_SECRET_FILE`. An internal Google app admits only your Workspace. With Google, the Workspace domain must also be allowed, and Google must report the address as verified.

InHouse can connect a self-hosted instance to the inhouse.technology sign-in and connector under an Enterprise agreement.

## Choose HTTPS

Claude's remote connector needs a public HTTPS URL with a trusted certificate.

### Caddy with a public IP

Use `HTTPS_MODE=caddy` and `CADDY_TLS=acme`. Point the hostname's DNS A record to the server's public IP and allow inbound TCP ports 80 and 443. Caddy obtains a Let's Encrypt certificate. `ACME_EMAIL` is an optional address for certificate expiry notices.

`CADDY_TLS=internal` is for tests. Claude does not trust its certificate. Use `SKIP_DNS_CHECK=true` only when a load balancer or NAT forwards ports 80/443 to this host and the DNS check cannot see that arrangement.

### Cloudflare Tunnel without a public IP

In Cloudflare Zero Trust, go to Networks > Tunnels and create a tunnel of type Cloudflared. Cloudflare shows install commands that end in a long token after `--token`: keep only the token, and do not run those commands, because the installer starts its own `cloudflared` container. Add a public hostname `os.example.com` with service type HTTP and URL `iho:8080`; Cloudflare creates the DNS record. The server needs outbound access to Cloudflare, and no inbound port. Write the token into a private file on the server, set its mode to 600, then set:

```ini
HTTPS_MODE=tunnel
TUNNEL_TOKEN_FILE=/home/ubuntu/iho-tunnel-token
```

Keep the same public hostname, callback and sign-in settings.

### An existing HTTPS proxy

Use `HTTPS_MODE=local` to start neither Caddy nor a tunnel. The server binds only to `127.0.0.1:LOCAL_PORT` (8080 by default). Configure the external HTTPS proxy separately and set:

```ini
HTTPS_MODE=local
LOCAL_PORT=8080
PUBLIC_URL=https://os.example.com
```

`PUBLIC_URL` is the external origin, without a path or trailing slash. Without an external proxy, local mode defaults to a loopback HTTP URL that Claude cannot reach directly.

An optional MCP gateway door is also available and is documented in [server/README.md](../server/README.md#behind-your-own-mcp-gateway).

## Verify and start in the chat

```bash
./install.sh status
./install.sh smoke
./install.sh doctor
```

Expect a completed installation, a running commit matching the checkout, healthy service and a successful backup. Also open `https://os.example.com/health` from a computer outside the server: the checks above run on the server itself. Smoke checks transport and authentication plumbing; it does not prove that a real person can sign in.

Then connect yourself first, as described in [Connect people](#connect-people), and ask the assistant to call `iho_whoami` to confirm the company, account and admin permissions.

An admin runs `setup-os` once for the company. Each person, including the admin, runs `setup-brain` and opens their first daily brief. The chat steps are in [Get started](customer/get-started.md).

Sign-in does not connect email, calendars or documents. Setup checks the expected source connections and asks for approval before reading them. Missing required connections can leave setup pending.

## Connect people

Give people the server's MCP address: `https://os.example.com/mcp`, with your hostname. It works in Claude and in ChatGPT. The inhouse.technology plugin for ChatGPT and Codex connects to the managed service, not to your server: in ChatGPT, people add your server as their own MCP plugin instead.

**Each person in Claude:** Customize > Connectors > **Add custom connector**, with a name such as InHouseOS and the address above, then **Connect**. Claude opens your login provider's page; after the person signs in with their company account, they return to Claude with the InHouseOS tools available. The installer prints the same steps at the end of each run.

**For the whole organization (Claude Team or Enterprise):** an owner can add the same custom connector in the organization's connector settings. Each person then selects **Connect** in their own settings and signs in. Adding it for the organization does not sign anyone in or admit anyone: every person still signs in with their own account and must pass the admission rules.

**Each person in ChatGPT:** at [chatgpt.com/plugins](https://chatgpt.com/plugins), select **+** > **Add custom MCP server**, with a name such as InHouseOS and the address above, OAuth as the authentication, then accept the elevated-risk warning and select **Create**. ChatGPT registers itself with your server and opens your login provider's page; after the person signs in, the InHouseOS tools are available in their chats. ChatGPT asks for confirmation before each tool that changes data. In a ChatGPT Business or Enterprise workspace, an admin must first give members the permission to create plugins with MCP servers. ChatGPT has no shortcuts such as `/bomdia`: people ask in words ("bom dia").

**Claude Code:** add the server, then sign in from the `/mcp` menu:

```bash
claude mcp add --transport http inhouseos https://os.example.com/mcp
```

### Who gets in

A person gets in when the login provider returns a verified e-mail address that belongs to `ALLOWED_DOMAINS` or is listed in `ALLOWED_EMAILS`, and the person has not been deactivated. Admins are the addresses in `ADMIN_EMAILS`. To change these lists, edit your answers file and run `./install.sh --config ~/iho-install.conf` again, or run `./install.sh --reconfigure` to answer the questions again. Do not edit them in `server/.env`: the installer writes them from your answers on every run. A change applies to people already connected too: an address or domain taken out of the lists stops working as soon as the installer restarts the server.

A sign-in lasts 30 days from the login, refreshed or not; then Claude sends the person to the login provider again. Change it with `SESSION_DAYS` in your answers file (`0`: no limit).

### The tracker in the browser (optional)

By default people use InHouseOS only through their assistant. With `TRACKER_WEB=true` in your answers file and `./install.sh --config ~/iho-install.conf` again, they also get read-only screens in the browser at `https://<hostname>/`: the tracker board, actions, decisions and projects, their own brain and the Compass. They sign in with the same login app and the same admission rules; nothing changes in the provider. `iho_whoami` then returns the address as `tracker_board`, and `setup-brain` gives it to each person.

### When the login is refused

The login page shows one of these messages:

| Message | What to do |
|---|---|
| `... is not part of this company's InHouseOS.` | Add the person's domain to `ALLOWED_DOMAINS` or their address to `ALLOWED_EMAILS`, as above. |
| `... is not verified by the sign-in provider.` | The provider did not confirm the address. Verify it in the provider, or see the `email_verified` note in [Choose sign-in](#choose-sign-in). |
| `... must sign in with the company's Google Workspace account.` | With Google, the person used an account outside your Workspace. They sign in with the Workspace account. |
| `The sign-in provider did not share an e-mail address.` | The login app must grant the `email` scope. |
| `... was deactivated; ask an admin to reactivate the account.` | An admin asks the assistant to reactivate the person (`person_reactivate`). |

Leaving the company is the opposite: an admin deactivates the person in the chat (`person_deactivate`), which ends their access at once. Removing the person only from the login provider stops new logins; a connection already signed in keeps working until its sign-in ends (`SESSION_DAYS`, 30 days by default).

## Backups and restore

The installer configures snapshots in `BACKUP_DIR`, mounted at `/backups`. An empty `BACKUP_DIR` uses the Docker volume `iho_iho-backups`. By default, the server writes a snapshot on startup and every 24 hours, keeping the newest seven. The server settings are `IHO_BACKUP_EVERY_HOURS` and `IHO_BACKUP_KEEP` in `server/.env`.

A snapshot includes the tracker database and git bundles with every ref for all brains, including private brains. Keep snapshots restricted to recovery operators. Service-level brain permissions do not prevent a host operator from accessing storage or backups.

Take a snapshot and copy the available snapshots into a directory owned by your installation user:

```bash
docker exec iho iho backup-now
./install.sh copy-backups ~/iho-snapshots
```

Use your own backup tool to send those copies off the server and verify recovery. The installer does not implement off-host backup delivery, including S3 delivery. `copy-backups` makes local copies; it does not send them elsewhere.

Snapshots exclude provider credentials, server environment, tunnel configuration and off-host backup policy. Keep private copies of the configuration separately. The separate search log is also excluded.

### Restore or move an instance

Prepare the destination using the installation steps above, with a compatible server version. Configure its sign-in, HTTPS and backups separately. Do not start people's onboarding before restoring. Agree on a final write window for a move so later source writes are not lost.

Personal brains come back only from a snapshot less than 30 days old, and not for people the snapshot or the destination already records as deactivated. An older snapshot restores the tracker, the Playbook and the Compass without any personal brain. This is deliberate: a personal brain is deleted 30 days after its owner is deactivated, and an old backup must not bring it back.

The destination only knows the deactivations in the snapshot and its own records, not those made on the source after the snapshot was taken. On a move, take the snapshot after the last deactivation on the source. Otherwise, right after the import and before anyone else signs in, an admin deactivates again (`person_deactivate`) everyone who left since the snapshot.

Check the archive's `manifest.json`: import accepts `iho-snapshot/1` and `iho-snapshot/2`. It records the release commit the snapshot came from. A company export or outer archive is not automatically a restorable snapshot. The manifest records the source version.

Copy the snapshot securely into the destination's configured backup folder. It must be readable by container uid 10001, and the folder must be traversable by that user. From the destination checkout, stop the server and import using the installed container's image, environment and volumes:

```bash
docker stop iho
docker run --rm --volumes-from iho \
  --env-file <(sed -E "s/^([A-Za-z_][A-Za-z0-9_]*)='(.*)'\$/\1=\2/" server/.env) \
  "$(docker inspect -f '{{.Config.Image}}' iho)" \
  iho import /backups/iho-backup-move.tar.gz
```

Replace the filename with your snapshot. `server/.env` quotes each value (`KEY='value'`), which Docker Compose reads as intended but `docker run --env-file` would pass on with the quotes, so the `sed` drops them; run it in bash or zsh. Never import against a running server. If the destination already contains data, import refuses to overwrite it. After confirming the destination and preserving anything needed, repeat the import with `--force` appended; it moves existing data into `replaced-*` directories. If import fails, leave the server stopped until resolved.

After successful import:

```bash
docker start iho
./install.sh status
./install.sh smoke
./install.sh doctor
```

Reconnect and call `iho_whoami`. Verify permissions, tracker items, Compass and each person's own brain. Confirm a new backup before retiring the source. Moving does not erase the source, old backups or `replaced-*` directories.

## Updates

From the same checkout:

```bash
./install.sh --apply
./install.sh status
./install.sh smoke
./install.sh doctor
```

`--apply` pulls with `git pull --ff-only` when the checkout has an upstream. Before applying a different commit to an existing installation, it takes a snapshot and stops if that fails. It rebuilds the server, keeps the data and retains the previous image. To apply a revision you already checked out, use `./install.sh --apply --no-pull`.

A plain rerun verifies a completed installation at the same commit. Use `./install.sh --reconfigure` to answer the configuration questions again.

After successful installs and updates, the installer prunes unused build cache and old InHouseOS image tags while keeping the running, checkout and previous images. `./install.sh prune` does this manually; `./install.sh prune --all` also removes build cache still in use. Neither removes data volumes or containers. If Docker still has less than 5 GiB free after pruning, grow the disk.

## Diagnostics

```bash
./install.sh doctor
./install.sh doctor --json --verbose
./install.sh doctor --fix
```

Report mode changes nothing. The doctor checks installation state, commit drift, containers, health, HTTPS, resources and backup age. `--fix` asks before supported safe repairs; `--fix --yes` allows those repairs without prompts. See [doctor](doctor.md) for checks, repair boundaries and exit codes.

## Uninstall or leave

Before stopping the service, take a final snapshot, copy it off-host and verify it. For migration, also verify the destination before retiring the source. Each person can request `brain_download_link` while authorized to download their own saved brain files; that download is not a full instance snapshot or complete history.

There is no installer uninstall command. Stop the server with `docker stop iho`, then remove the deployment's containers using your Docker administration tools: `iho`, and `iho-caddy` or `iho-cloudflared` when used. Remove the public route and login app when no longer needed.

Decide separately whether to retain or delete `iho_iho-data`, the backup folder or volume, copied snapshots, `replaced-*` directories and configuration files containing secrets. Stopping containers or exporting data does not erase these copies.
