# InHouseOS doctor

Run from the checkout:

```bash
./install.sh doctor
./install.sh doctor --json --verbose
./install.sh doctor --lint
./install.sh doctor --fix --yes
```

The installer is the entry point and passes its checkout, state directory, server
environment and saved answers to `scripts/doctor.py`. The host script uses Python's
standard library and the installer's Docker, curl, git and openssl tools. Its JSON
output follows a versioned contract (version 2, with `product: "iho"`).

Report mode and `--lint` change nothing. `--fix` attempts only safe repairs, in check
order, and immediately checks their result. It asks before each repair on a terminal.
Without a terminal, or with `--json`, it requires `--yes`; otherwise it applies nothing
and says so. `--verbose` includes evidence in human output. JSON always includes evidence.
Human output goes to stderr; `--json` puts only the JSON document on stdout.

Exit codes are 0 with no remaining failures, 1 with any failure, and 2 for invalid
arguments (including `--fix --lint`). Warnings alone return 0. The report ends with
**Fix now**, **Recommended**, and **Repaired**, also counted in the JSON summary.

## Checks

| Name | What it reads and when it warns or fails |
| --- | --- |
| `install-state` | `.iho/state.env`: `STATUS=completed` is OK. `failed` fails and names `FAILED_STAGE`. `running` warns if an installer process belongs to this checkout, otherwise fails as interrupted. A missing state file fails as “not installed here” and has no repair. |
| `running-commit` | Checkout `git rev-parse HEAD`, tracked-file dirtiness (the installer's `commit_sha` rules), state `INSTALLED_COMMIT`, and the container's image tag (12-character tags accepted). Any disagreement warns. A `-dirty` checkout or image warns and makes applying unsafe. No installed commit yet is not applicable. |
| `server-container` | Docker inspect of `iho`: stopped, absent, unhealthy or starting fails; running with no healthcheck or a healthy check is OK. Evidence includes restart count. Docker missing on an installed box fails here. |
| `local-health` | GET `http://127.0.0.1:LOCAL_PORT/health`, 5 seconds. No answer or non-200 fails. A reported `commit_sha` (or `commit`) differing from `INSTALLED_COMMIT` also fails. |
| `public-health` | GET `PUBLIC_URL/health`, 10 seconds. No answer or non-200 fails. Evidence contains the status code, never headers. |
| `https` | `HTTPS_MODE=tunnel`: `iho-cloudflared` must run. `caddy`: `iho-caddy` must run; with `CADDY_TLS=acme`, read the certificate's notAfter over loopback using SNI. Expired fails; 14 days or less warns; more than 14 days is OK. An unreadable certificate fails. `local` is not applicable. |
| `disk` | Free bytes on `/data` and `/backups` inside `iho`, so named volumes, bind mounts and rootless Docker use their actual filesystems. Less than 10 GiB warns; less than 2 GiB fails. Also free bytes in Docker's root directory (`docker info`), where an update needs 5 GiB: less warns. And the build cache from `docker system df`: 1 GB or more reclaimable warns and proposes `prune-build-cache`. All of them appear in evidence. With the `iho` container down, the Docker figures alone are reported. |
| `memory` | Linux `/proc/meminfo`, `MemAvailable / MemTotal`: less than 10% warns; less than 3% fails. Non-Linux or a kernel without MemAvailable is not applicable. |
| `backup-age` | Newest `iho-backup-*.tar.gz` in the server's configured backup directory (the installer's `BACKUP_DIR`, mounted at `/backups`, or the named volume). Older than 36 hours warns; older than 72 hours, or no snapshot, fails. Uses the container's user to read its private backup directory. |
| `search-log` | Enabled unless `IHO_SEARCH_LOG_ENABLED=false` in `server/.env` (the server default is enabled). Reads only the count of expired aggregate rows using `search_log_retention_days` and the server's ISO-week boundary, including its early boundary-week expiry. Expired rows warn; unreadable data fails. No search terms are returned. |
| `brain-access` | Reads `iho.db` read-only and lists `/data/repos/shared/`, by `iho.diagnostics.brain_access_status`: counts of `shared/<name>` brains, access-group memberships, grants that are no longer active (read grants, group grants, grants on anything but `company`) and people who wrote `company` only through a group. Any of them warns; unreadable data fails. Counts only: no emails, brain names or content. See [Brain access leftovers](#brain-access). |

Unavailable checks appear in `not_applicable` with their reason, including disabled
modules and Docker-dependent checks when Docker is missing. An installed box missing
Docker still fails `server-container`. An existing installation with an unreachable
Docker daemon fails `server-container`; container-only diagnostics are not applicable.
Unreadable storage fails its check. An older running image lacking the new read-only
diagnostics is not applicable for those checks until the checkout is applied. No installation state
means the installation-dependent checks are not applicable, without automatic installation.
An active installer defers further installer repairs to avoid overlapping runs.

## Brain access

Since LAB-265 the only brains are each person's own, the Playbook (every member reads it) and
agents' brains; grants only say who besides admins writes the Playbook (`person/<email>` or
`company/*`). Older instances can still hold `shared/<name>` brains, access groups and read or group
grants. They grant nothing and nothing was deleted. The server's startup log names them, with the
members of any group that had a write grant on `company`. There is no automatic repair:

1. An admin redoes each group write grant per person (`brain_grant kind=person`) and removes the
   inactive grants `brain_grants` lists (`brain_revoke`).
2. An admin decides what to keep from each shared brain (promote pages into the Playbook, or ask
   for a company export first, which still includes them).
3. Then an operator removes what is left, with a snapshot first:
   `docker exec iho iho backup-now`, then
   `docker exec iho python3 -c "import sqlite3; sqlite3.connect('/data/iho.db').execute('DELETE FROM brain_group_members').connection.commit()"`
   and `docker exec iho rm -rf /data/repos/shared`.

## Repairs

| Id | Safe? | Command and reason |
| --- | --- | --- |
| `rerun-install` | Yes, for a clean checkout | `./install.sh --non-interactive --yes` when the installed commit equals the checkout, or there is no installed commit yet. Otherwise `./install.sh --apply --no-pull --yes --non-interactive`. The installer continues from what exists and keeps company data. Applying a dirty checkout requires review and is unsafe. |
| `apply-checkout` | Yes for clean checkout and image; no when dirty | `./install.sh --apply --no-pull --yes --non-interactive`. Updates the server to the checkout, with a required snapshot before updating an existing server. For a stopped container the installer runs `iho backup-now` using its old image and volumes. Tracked local edits need a person's decision. |
| `backup-now` | Yes | `docker exec iho iho backup-now`. Writes a new snapshot and uses the same retention as the scheduled backup. |
| `prune-build-cache` | Yes | `./install.sh prune`. Removes unused Docker build cache and `iho-server` tags other than the running, current-checkout and rollback ones (see [updates](self-host.md#updates)). Never volumes, containers, an image in use or other products' images. Changes no file, so `repaired.backup` is null. If the disk is still short afterwards the check stays a warning: grow the disk. |

`rerun-install` and `apply-checkout` share one installer action and run at most once
per invocation, even when several checks propose them. A command returning success
only counts as repaired when its check is OK afterwards. Unsafe repairs are printed
but never executed. There is no separate search-log repair: the existing
`server/src/iho/search_log.py:_db` prunes on `record` and admin `search_gaps` access.
The doctor only points to this existing server behavior.

Before invoking the installer, existing configuration and state files are copied to
`.iho/doctor-backups/<UTC timestamp>/<relative path>`, with private directories (0700)
and copies (0600). This includes `server/.env`, saved answers, tunnel and Caddy
configuration. Paths outside the checkout are preserved under `external/`. Installer
repairs are also unsafe if git cannot identify the checkout commit.
The installer's `--apply` uses its own data snapshot, aborts if that snapshot fails,
and prints its path; the doctor records it in `repaired.backup`, or null if no path
was printed. Configuration copies remain in doctor-backups independently. For a
plain rerun, `repaired.backup` identifies the configuration backup directory.
`backup-now` uses the scheduled snapshot/retention policy and records null: it does
not replace a pre-existing snapshot file.

All output, including captured repair failures, is redacted by the values in
`server/.env` and `.iho/tunnel.env` (values of at least eight characters), and by
token-shaped patterns. Long commit hashes also match the contract's long-token
rule and may appear as `[redacted]`; comparisons happen before redaction.
Neither health response headers nor search terms enter
evidence. Diagnostics disable Python bytecode writes in the container. Database
inspection opens SQLite read-only and never calls startup, rebuild or prune. For a
live WAL it takes shared OS locks against writers, checkpoints and recovery, then
uses SQLite's private heap WAL index to avoid changing shared read marks. Busy
databases, a WAL without its shared index, or a changing snapshot are reported
unavailable for retry instead of changing or creating a sidecar.

## Tests

```bash
bash scripts/tests/install-test.sh
bash scripts/tests/doctor-test.sh
cd server && .venv/bin/python -m pytest tests/test_search_log.py
```

The fake installation stubs Docker, curl, git, process discovery and the installer.
It checks fix ordering and deduplication, the build-cache report and prune, post-repair status, private backups,
read-only file hashes, unattended refusal, redaction, JSON fields and exit codes.
Server tests cover the search log's retention and read-only status.
