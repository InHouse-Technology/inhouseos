#!/usr/bin/env bash
# InHouseOS: install the iho-server on a clean VM with public HTTPS (docs/self-host.md).
#
#   ./install.sh                                  ask the questions, show the plan, install
#   ./install.sh --config FILE                    answers from FILE (format: deploy/install.example.conf)
#   ./install.sh --non-interactive --config FILE  for agents: no prompts at all; stops on anything missing
#   ./install.sh --plan [--config FILE]           what would happen; changes nothing
#   ./install.sh --apply                          update to the checkout's commit (git pull --ff-only first,
#                                                 unless --no-pull), snapshot before, data kept
#   ./install.sh status [--json]                  URL, commit, containers, health, backup, certificate
#   ./install.sh doctor [--json] [--verbose] [--lint] [--fix [--yes]]  diagnose; repair safe issues
#   ./install.sh smoke                            the checks that decide "installed", again
#   ./install.sh prune [--all]                    free Docker disk: unused build cache and old iho-server
#                                                 images (never volumes, running images or other products)
#   ./install.sh copy-backups DIR                 copy the snapshots to DIR, readable by you (for rclone etc.)
#   ./install.sh guide google [--host H]          how to create the login app, with the exact redirect URI
#
# Options: --yes (no confirmation)  --reconfigure (ask again, ignore saved answers)  --no-pull
#
# Re-running is safe: every stage checks before it acts, so an installed box changes nothing and a
# failed run continues from where it stopped. Secrets (the login client secret, a tunnel token) are
# typed hidden or read from a file you name; they go to server/.env or .iho/tunnel.env (0600) and are
# never printed. Needs bash, Docker with Compose v2, curl and python3. No sudo: when the machine
# needs a root-level change, the installer stops and prints the command.
set -euo pipefail

IHO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATE_DIR="${IHO_STATE_DIR:-$IHO_ROOT/.iho}"
SERVER_ENV="${IHO_SERVER_ENV:-$IHO_ROOT/server/.env}"
COMPOSE_FILE="$IHO_ROOT/deploy/compose.yaml"
CONF_FILE="$STATE_DIR/install.conf"
STATE_FILE="$STATE_DIR/state.env"
COMPOSE_ENV="$STATE_DIR/compose.env"
TUNNEL_ENV="$STATE_DIR/tunnel.env"
CADDY_DIR="$STATE_DIR/caddy"
IMAGE_REPO="iho-server"
SMOKE_CLIENT_NAME="iho-install-smoke"
CLAUDE_REDIRECT="https://claude.ai/api/mcp/auth_callback"

# ------------------------------------------------------------------ output
# Human output goes to stderr; stdout carries data (status --json).
_out() { printf '%s\n' "$*" >&2; }
log()  { _out "    $*"; }
step() { _out "==> $*"; }
ok()   { _out "[ok] $*"; }
warn() { _out "[!!] $*"; }
fail() { _out "[xx] $*"; }
die()  { fail "$*"; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }
quiet() { local out; out="$("$@" 2>&1)" || { printf '%s\n' "$out" >&2; return 1; }; }
lower() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }
trim() { local v="$1"; v="${v#"${v%%[![:space:]]*}"}"; v="${v%"${v##*[![:space:]]}"}"; printf '%s' "$v"; }
now() { date +%s; }

# ------------------------------------------------------------------ configuration
# The answers. Never a secret here: the secret is a file path or typed at the prompt.
CONF_KEYS="IHO_HOSTNAME HTTPS_MODE CADDY_TLS ACME_EMAIL TUNNEL_TOKEN_FILE AUTH_PROVIDER OIDC_ISSUER
OIDC_CLIENT_ID OIDC_CLIENT_SECRET_FILE ADMIN_EMAILS ALLOWED_DOMAINS ALLOWED_EMAILS COMPANY_NAME COMPANY_LANGUAGE BACKUP_DIR
LOCAL_PORT SKIP_DNS_CHECK IHT_ISSUER PUBLIC_URL GATEWAY_ISSUER GATEWAY_AUDIENCE GATEWAY_SCOPE GATEWAY_JWKS_URL
WRITE_GRANT_PATHS WRITE_GRANT_DELETES TRACKER_WEB TRACKER_ADMIN_EMAILS PERSONAL_AGENTS OIDC_TRUST_MISSING_EMAIL_VERIFIED SESSION_DAYS"
reset_conf() {
  IHO_HOSTNAME=""; HTTPS_MODE="caddy"; CADDY_TLS="acme"; ACME_EMAIL=""; TUNNEL_TOKEN_FILE=""
  AUTH_PROVIDER="google"; OIDC_ISSUER=""; OIDC_CLIENT_ID=""; OIDC_CLIENT_SECRET_FILE=""
  ADMIN_EMAILS=""; ALLOWED_DOMAINS=""; ALLOWED_EMAILS=""; COMPANY_NAME=""; COMPANY_LANGUAGE=""; BACKUP_DIR="$HOME/iho-backups"
  LOCAL_PORT="8080"; SKIP_DNS_CHECK="false"; PUBLIC_URL=""; IHT_ISSUER="https://inhouse.technology"
  GATEWAY_ISSUER=""; GATEWAY_AUDIENCE=""; GATEWAY_SCOPE=""; GATEWAY_JWKS_URL=""
  WRITE_GRANT_PATHS=""; WRITE_GRANT_DELETES="true"
  TRACKER_WEB="false"; TRACKER_ADMIN_EMAILS=""
  PERSONAL_AGENTS=""; OIDC_TRUST_MISSING_EMAIL_VERIFIED=""; SESSION_DAYS=""
}

check_auth_provider() {
  case "$(lower "$(trim "$1")")" in
    entra|microsoft) _out "AUTH_PROVIDER=$(lower "$(trim "$1")") was removed; for Microsoft Entra ID use AUTH_PROVIDER=oidc with OIDC_ISSUER=https://login.microsoftonline.com/<tenant-id>/v2.0 (docs/self-host.md)."; exit 1 ;;
  esac
}

# parse_conf FILE: KEY=value lines, '#' comments, optional quotes. Never sourced: a value is text,
# not shell. Unknown keys stop (a typo must not pass silently); a secret value is refused.
parse_conf() {
  local file="$1" line key val n=0 pass
  [ -r "$file" ] || die "cannot read config file $file"
  # Reject a retired provider before obsolete config keys can obscure the migration message.
  for pass in provider keys; do
    n=0
    while IFS= read -r line || [ -n "$line" ]; do
      n=$((n + 1))
      line="$(trim "${line%$'\r'}")"
      case "$line" in ''|'#'*) continue ;; esac
      case "$line" in *=*) ;; *) die "$file line $n: expected KEY=value" ;; esac
      key="$(trim "${line%%=*}")"; val="$(trim "${line#*=}")"
      case "$val" in \"*\") val="${val#\"}"; val="${val%\"}" ;; \'*\') val="${val#\'}"; val="${val%\'}" ;; esac
      [ "$key" != AUTH_PROVIDER ] || check_auth_provider "$val"
      [ "$pass" != provider ] || continue
      case "$key" in
        OIDC_CLIENT_SECRET|TUNNEL_TOKEN|*SECRET|*PASSWORD|*TOKEN)
          die "$file line $n: $key holds a secret; secrets never go in the config. Use ${key}_FILE (a path) or type it at the prompt." ;;
      esac
      # Answers saved before Microsoft sign-in was removed carry ENTRA_TENANT (empty): ignore it;
      # the next write_conf leaves it out. AUTH_PROVIDER=entra itself still stops above.
      [ "$key" != ENTRA_TENANT ] || continue
      case " $(printf '%s' "$CONF_KEYS" | tr '\n' ' ') " in
        *" $key "*) printf -v "$key" '%s' "$val" ;;
        *) die "$file line $n: unknown key $key (known: $(printf '%s' "$CONF_KEYS" | tr '\n' ' '))" ;;
      esac
    done < "$file"
  done
}

# write_conf FILE: the answers, without secrets, so a re-run asks nothing.
write_conf() {
  local file="$1" key tmp
  tmp="$(mktemp "$(dirname "$file")/.conf.XXXXXX")"
  {
    printf '# Answers for install.sh, written %s. No secrets live here.\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    for key in $CONF_KEYS; do printf '%s=%s\n' "$key" "${!key}"; done
  } > "$tmp"
  chmod 600 "$tmp"; mv "$tmp" "$file"
}

# local mode with PUBLIC_URL set to an HTTPS origin other than this machine: a proxy in front, so claude.ai can connect
local_reachable() { case "$PUBLIC_URL" in https://127.0.0.1*|https://localhost*|https://\[::1\]*|http://*) return 1 ;; https://*) return 0 ;; *) return 1 ;; esac; }
valid_host() { printf '%s' "$1" | grep -Eq '^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]$'; }
valid_email() { printf '%s' "$1" | grep -Eq '^[A-Za-z0-9._%+-]+@([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$'; }
# norm_list "a, B ,c" -> "a,b,c"
norm_list() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]' | tr -d ' \t' | sed -e 's/,,*/,/g' -e 's/^,//' -e 's/,$//'; }

# valid_url URL origin|issuer: origins have no path; issuers allow a path, HTTPS or local HTTP.
valid_url() {
  python3 - "$1" "$2" <<'PYURL'
import sys
from urllib.parse import urlsplit
try:
    raw, kind = sys.argv[1:]
    u = urlsplit(raw)
    assert u.scheme in {"http", "https"} and u.hostname and u.port != 0
    assert not (u.username or u.password or u.query or u.fragment)
    assert not any(c.isspace() or c in "'\\\"" for c in raw)
    assert "?" not in raw and "#" not in raw
    if kind == "origin":
        assert not u.path
    else:
        assert not raw.endswith("/")
        assert u.scheme == "https" or u.hostname in {"localhost", "127.0.0.1"}
except (ValueError, AssertionError):
    sys.exit(1)
PYURL
}

# validate_conf: normalizes and checks the answers; derives the issuer. Lists every problem at once.
validate_conf() {
  local errs="" e d
  check_auth_provider "$AUTH_PROVIDER"
  IHO_HOSTNAME="$(lower "$(trim "$IHO_HOSTNAME")")"; IHO_HOSTNAME="${IHO_HOSTNAME#https://}"; IHO_HOSTNAME="${IHO_HOSTNAME%/}"
  HTTPS_MODE="$(lower "$HTTPS_MODE")"; CADDY_TLS="$(lower "$CADDY_TLS")"; AUTH_PROVIDER="$(lower "$AUTH_PROVIDER")"
  ADMIN_EMAILS="$(norm_list "$ADMIN_EMAILS")"; ALLOWED_DOMAINS="$(norm_list "$ALLOWED_DOMAINS")"
  ALLOWED_EMAILS="$(norm_list "$ALLOWED_EMAILS")"; ACME_EMAIL="$(trim "$ACME_EMAIL")"
  SKIP_DNS_CHECK="$(lower "$SKIP_DNS_CHECK")"
  if [ "$HTTPS_MODE" = local ]; then :
  elif [ -z "$IHO_HOSTNAME" ]; then errs="$errs\n  IHO_HOSTNAME is required (the public name, e.g. os.example.com)"
  elif ! valid_host "$IHO_HOSTNAME"; then errs="$errs\n  IHO_HOSTNAME '$IHO_HOSTNAME' is not a host name (no scheme, no port, no path)"
  elif printf '%s' "$IHO_HOSTNAME" | grep -Eq '^[0-9.]+$|(^|\.)localhost$'; then errs="$errs\n  IHO_HOSTNAME must be a public name: claude.ai connects only to a public HTTPS URL"; fi
  case "$HTTPS_MODE" in
    caddy) case "$CADDY_TLS" in acme|internal) ;; *) errs="$errs\n  CADDY_TLS must be acme or internal (internal is for tests only)" ;; esac
           [ -z "$ACME_EMAIL" ] || valid_email "$ACME_EMAIL" || errs="$errs\n  ACME_EMAIL '$ACME_EMAIL' is not an e-mail" ;;
    tunnel|local) : ;;
    *) errs="$errs\n  HTTPS_MODE must be caddy (public IP, Let's Encrypt), tunnel (Cloudflare Tunnel) or local (loopback only)" ;;
  esac
  case "$AUTH_PROVIDER" in
    iht)
      OIDC_PROVIDER=""; OIDC_ISSUER=""
      valid_url "$IHT_ISSUER" issuer || errs="$errs\n  IHT_ISSUER is required: HTTPS issuer without trailing slash (HTTP only on localhost / 127.0.0.1)" ;;
    google) OIDC_PROVIDER="google"; OIDC_ISSUER="https://accounts.google.com" ;;
    oidc) OIDC_PROVIDER="oidc"; OIDC_ISSUER="$(trim "$OIDC_ISSUER")"; OIDC_ISSUER="${OIDC_ISSUER%/}"
      printf '%s' "$OIDC_ISSUER" | grep -Eq '^https://[^ ]+$' || errs="$errs\n  OIDC_ISSUER must be the provider's https issuer URL" ;;
    *) errs="$errs\n  AUTH_PROVIDER must be google, oidc or iht" ;;
  esac
  # optional REST provider door for the company's own MCP gateway; empty issuer: off
  GATEWAY_ISSUER="$(trim "$GATEWAY_ISSUER")"; GATEWAY_ISSUER="${GATEWAY_ISSUER%/}"
  GATEWAY_AUDIENCE="$(trim "$GATEWAY_AUDIENCE")"; GATEWAY_SCOPE="$(trim "$GATEWAY_SCOPE")"
  GATEWAY_JWKS_URL="$(trim "$GATEWAY_JWKS_URL")"
  if [ -n "$GATEWAY_ISSUER" ]; then
    valid_url "$GATEWAY_ISSUER" issuer || errs="$errs\n  GATEWAY_ISSUER must be the gateway's HTTPS issuer URL (HTTP only on localhost / 127.0.0.1)"
    [ -z "$GATEWAY_JWKS_URL" ] || printf '%s' "$GATEWAY_JWKS_URL" | grep -Eq "^https?://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~/%-]*)?$" \
      || errs="$errs\n  GATEWAY_JWKS_URL must be an http(s) URL without query or fragment"
    [ -n "$GATEWAY_AUDIENCE" ] || errs="$errs\n  GATEWAY_AUDIENCE is required when GATEWAY_ISSUER is set"
    printf '%s' "$GATEWAY_SCOPE" | grep -Eq '^[^[:space:]]+$' || errs="$errs\n  GATEWAY_SCOPE is required when GATEWAY_ISSUER is set: one scope, no spaces"
  else
    GATEWAY_AUDIENCE=""; GATEWAY_SCOPE=""; GATEWAY_JWKS_URL=""
  fi
  # what a write grant may change in the Playbook (admins are never limited)
  WRITE_GRANT_PATHS="$(printf '%s' "$WRITE_GRANT_PATHS" | tr -d ' ')"; WRITE_GRANT_DELETES="$(lower "$(trim "$WRITE_GRANT_DELETES")")"
  [ -z "$WRITE_GRANT_PATHS" ] || printf '%s' "$WRITE_GRANT_PATHS" | grep -Eq "^[A-Za-z0-9._*?!/,-]*$" || errs="$errs\n  WRITE_GRANT_PATHS takes comma-separated globs (letters, digits, . _ - / * ? and a leading !)"
  case "$WRITE_GRANT_DELETES" in true|false) ;; "") WRITE_GRANT_DELETES=true ;; *) errs="$errs\n  WRITE_GRANT_DELETES must be true or false" ;; esac
  # the tracker's screens in the browser (off by default; they sign in through the instance's own login)
  TRACKER_WEB="$(lower "$(trim "$TRACKER_WEB")")"; TRACKER_ADMIN_EMAILS="$(norm_list "$TRACKER_ADMIN_EMAILS")"
  case "$TRACKER_WEB" in true|false) ;; "") TRACKER_WEB=false ;; *) errs="$errs\n  TRACKER_WEB must be true or false" ;; esac
  # TRACKER_WEB through iht: with AUTH_PROVIDER=iht the screens sign in at iht's own OpenID provider, with
  # the login client iht made for this company (OIDC_CLIENT_ID, secret in OIDC_CLIENT_SECRET_FILE).
  if [ "$AUTH_PROVIDER" = iht ]; then
    if [ "$TRACKER_WEB" = true ]; then OIDC_PROVIDER="oidc"; OIDC_ISSUER="$IHT_ISSUER"
    else OIDC_CLIENT_ID=""; OIDC_CLIENT_SECRET_FILE=""; fi
  fi
  # personal agents (Agents plan): empty keeps whatever server/.env already says
  PERSONAL_AGENTS="$(lower "$(trim "$PERSONAL_AGENTS")")"
  case "$PERSONAL_AGENTS" in ""|true|false) ;; *) errs="$errs\n  PERSONAL_AGENTS must be true, false or empty" ;; esac
  OIDC_TRUST_MISSING_EMAIL_VERIFIED="$(lower "$(trim "$OIDC_TRUST_MISSING_EMAIL_VERIFIED")")"
  case "$OIDC_TRUST_MISSING_EMAIL_VERIFIED" in ""|true|false) ;; *) errs="$errs\n  OIDC_TRUST_MISSING_EMAIL_VERIFIED must be true, false or empty" ;; esac
  # how long a sign-in lasts before the person goes back to the provider; empty keeps what server/.env says
  SESSION_DAYS="$(trim "$SESSION_DAYS")"
  if [ -n "$SESSION_DAYS" ]; then
    if [[ "$SESSION_DAYS" =~ ^[0-9]{1,4}$ ]]; then SESSION_DAYS="$((10#$SESSION_DAYS))"
    else errs="$errs\n  SESSION_DAYS must be a number of days (0: no limit) or empty"; fi
  fi
  OIDC_CLIENT_ID="$(trim "$OIDC_CLIENT_ID")"
  if [ "$AUTH_PROVIDER" = iht ] && [ "$TRACKER_WEB" = false ]; then :
  elif [ -z "$OIDC_CLIENT_ID" ]; then errs="$errs\n  OIDC_CLIENT_ID is required (from the login app you created; with iht, the one iht made for TRACKER_WEB)"
  elif ! printf '%s' "$OIDC_CLIENT_ID" | grep -Eq "^[A-Za-z0-9._:-]+$"; then errs="$errs\n  OIDC_CLIENT_ID has characters a client ID does not have"; fi
  [ -n "$ADMIN_EMAILS" ] || errs="$errs\n  ADMIN_EMAILS is required (who administers this server)"
  for e in $(printf '%s' "$ADMIN_EMAILS,$ALLOWED_EMAILS" | tr ',' ' '); do valid_email "$e" || errs="$errs\n  '$e' is not an e-mail"; done
  if [ -z "$ALLOWED_DOMAINS" ] && [ -z "$ALLOWED_EMAILS" ]; then
    ALLOWED_DOMAINS="$(printf '%s' "${ADMIN_EMAILS%%,*}" | sed 's/.*@//')"
  fi
  for d in $(printf '%s' "$ALLOWED_DOMAINS" | tr ',' ' '); do valid_host "$d" || errs="$errs\n  '$d' is not a domain"; done
  # With AUTH_PROVIDER=iht, iht's membership decides who signs in (people_auth): the lists only admit
  # people at the gateway door, so an admin outside them is refused only when that door is on.
  if [ "$AUTH_PROVIDER" != iht ] || [ -n "$GATEWAY_ISSUER" ]; then
    for e in $(printf '%s' "$ADMIN_EMAILS" | tr ',' ' '); do
      d="${e#*@}"
      case ",$ALLOWED_DOMAINS,$ALLOWED_EMAILS," in *",$d,"*|*",$e,"*) ;; *) errs="$errs\n  admin $e can not sign in: add $d to ALLOWED_DOMAINS or $e to ALLOWED_EMAILS" ;; esac
    done
  fi
  printf '%s' "$COMPANY_NAME" | grep -q "['\"\\\\\$]" && errs="$errs\n  COMPANY_NAME may not contain quotes, backslashes or \$"
  case "$COMPANY_LANGUAGE" in ""|pt|en) ;; *) errs="$errs\n  COMPANY_LANGUAGE must be pt or en" ;; esac
  if ! [[ "$LOCAL_PORT" =~ ^[0-9]{1,5}$ ]] || [ "$((10#$LOCAL_PORT))" -lt 1 ] || [ "$((10#$LOCAL_PORT))" -gt 65535 ]; then errs="$errs\n  LOCAL_PORT must be a port number from 1 to 65535"; fi
  case "$BACKUP_DIR" in ''|/*) ;; "~/"*) BACKUP_DIR="$HOME/${BACKUP_DIR#\~/}" ;; *) errs="$errs\n  BACKUP_DIR must be an absolute path (or empty for a Docker volume)" ;; esac
  case "$SKIP_DNS_CHECK" in true|false) ;; *) errs="$errs\n  SKIP_DNS_CHECK must be true or false" ;; esac
  if [ "$HTTPS_MODE" = local ]; then
    PUBLIC_URL="${PUBLIC_URL:-http://127.0.0.1:$LOCAL_PORT}"
    valid_url "$PUBLIC_URL" origin || errs="$errs\n  PUBLIC_URL must be http(s)://host[:port], no path, credentials, query or fragment"
  else
    PUBLIC_URL="https://$IHO_HOSTNAME"
  fi
  if [ -n "$errs" ]; then fail "the answers have problems:"; printf '%b\n' "$errs" >&2; return 1; fi
  REDIRECT_URI=""
  [ "$AUTH_PROVIDER" = iht ] && [ "$TRACKER_WEB" = false ] || REDIRECT_URI="$PUBLIC_URL/oauth/callback"
  case "$AUTH_PROVIDER" in
    google) printf '%s' "$OIDC_CLIENT_ID" | grep -q '\.apps\.googleusercontent\.com$' || warn "a Google client ID ends in .apps.googleusercontent.com; check OIDC_CLIENT_ID" ;;
  esac
  return 0
}

# ------------------------------------------------------------------ secrets
# read_secret_file PATH VAR: the file's first line, trimmed, into VAR. The value is never printed.
# A JSON file is the client file Google offers to download: its client_secret is the value.
read_secret_file() {
  local path="$1" var="$2" v
  [ -f "$path" ] || { fail "secret file $path does not exist"; return 1; }
  [ -r "$path" ] || { fail "secret file $path is not readable"; return 1; }
  IFS= read -r v < "$path" || [ -n "$v" ] || { fail "secret file $path is empty"; return 1; }
  v="$(trim "${v%$'\r'}")"
  case "$v" in "{"*) google_client_json "$path" "$var"; return ;; esac
  printf -v "$var" '%s' "$v"
}
# google_client_json PATH VAR: client_secret of a Google OAuth client file ({"web": {...}}) into VAR,
# after checking its client_id is OIDC_CLIENT_ID. Messages name the client, never the secret.
google_client_json() {
  local path="$1" var="$2" out id secret
  out="$(python3 -c '
import json, sys
try:
    d = json.load(open(sys.argv[1]))
    c = d.get("web") or d.get("installed") or {}
except Exception:
    sys.exit(1)
if not c.get("client_secret"):
    sys.exit(2)
print(c.get("client_id", "")); print(c["client_secret"])
' "$path" 2>/dev/null)"
  case $? in
    0) ;;
    2) fail "secret file $path is JSON without a client_secret (expected the client file from Google Cloud > Credentials)"; return 1 ;;
    *) fail "secret file $path looks like JSON but cannot be read as one"; return 1 ;;
  esac
  id="${out%%$'\n'*}"; secret="${out#*$'\n'}"
  if [ -n "$OIDC_CLIENT_ID" ] && [ -n "$id" ] && [ "$id" != "$OIDC_CLIENT_ID" ]; then
    fail "secret file $path is for client $id, but OIDC_CLIENT_ID is $OIDC_CLIENT_ID"; return 1
  fi
  printf -v "$var" '%s' "$secret"
}
# check_secret NAME VALUE: shape only; messages never carry the value.
check_secret() {
  local name="$1" v="$2"
  [ -n "$v" ] || { fail "$name is empty"; return 1; }
  [ "${#v}" -ge 8 ] || { fail "$name is too short to be real (${#v} characters)"; return 1; }
  case "$v" in *"'"*|*'"'*|*'\'*|*' '*) fail "$name has a quote, backslash or space: copy it again"; return 1 ;; esac
  return 0
}
# A Cloudflare tunnel token is base64 of {"a": account, "t": tunnel id, "s": secret}.
check_tunnel_token() {
  local v="$1"
  check_secret "the tunnel token" "$v" || return 1
  printf '%s' "$v" | python3 -c '
import base64, json, sys
raw = sys.stdin.read().strip()
try:
    d = json.loads(base64.b64decode(raw + "=" * (-len(raw) % 4)))
    assert isinstance(d, dict) and all(d.get(k) for k in ("a", "t", "s"))
except Exception:
    sys.exit(1)
' 2>/dev/null || { fail "the tunnel token is not a Cloudflare tunnel token (Zero Trust > Networks > Tunnels > your tunnel > the token after --token)"; return 1; }
}
env_get() { # env_get FILE KEY: the value, quotes removed (empty when missing)
  local file="$1" key="$2" line v
  [ -f "$file" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in "$key="*) v="${line#*=}"; v="${v#\'}"; v="${v%\'}"; v="${v#\"}"; v="${v%\"}"; printf '%s' "$v"; return 0 ;; esac
  done < "$file"
}

# resolve_secrets: OIDC_SECRET (and TUNNEL_TOKEN for tunnel) from the file named in the config,
# the hidden prompt, or what server/.env already has. Sets SECRET_SOURCE for the plan.
resolve_secrets() {
  OIDC_SECRET=""; SECRET_SOURCE=""; TUNNEL_TOKEN=""; TUNNEL_SOURCE=""
  if [ "$AUTH_PROVIDER" != iht ] || [ "$TRACKER_WEB" = true ]; then
    get_secret "client secret of the login app" "$OIDC_CLIENT_SECRET_FILE" "$(env_get "$SERVER_ENV" IHO_OIDC_CLIENT_SECRET)" \
      "server/.env" OIDC_SECRET SECRET_SOURCE \
      "no client secret: set OIDC_CLIENT_SECRET_FILE to a file that holds it (the person writes it there, not the agent)" || return 1
    [ -z "$OIDC_SECRET" ] || check_secret "the client secret" "$OIDC_SECRET" || return 1
  fi
  [ "$HTTPS_MODE" = tunnel ] || return 0
  get_secret "Cloudflare tunnel token" "$TUNNEL_TOKEN_FILE" "$(env_get "$TUNNEL_ENV" TUNNEL_TOKEN)" \
    ".iho/tunnel.env" TUNNEL_TOKEN TUNNEL_SOURCE "no tunnel token: set TUNNEL_TOKEN_FILE to a file that holds it" || return 1
  [ -z "$TUNNEL_TOKEN" ] || check_tunnel_token "$TUNNEL_TOKEN"
}
# get_secret LABEL FILE STORED STORED_WHERE OUTVAR SOURCEVAR MISSING_MSG: from the file named in the
# answers; else, interactively, the hidden prompt (Enter keeps a stored one); else the stored one.
get_secret() {
  local label="$1" file="$2" stored="$3" where="$4" out="$5" src="$6" missing="$7" typed=""
  if [ -n "$file" ] && [ -f "$file" ]; then
    read_secret_file "$file" "$out" || return 1; printf -v "$src" '%s' "file $file"; return 0
  fi
  [ -z "$file" ] || [ -z "$stored" ] || log "$file is gone; keeping the $label already in $where"
  if [ "$NON_INTERACTIVE" = false ] && [ "$MODE" != plan ] && { [ -z "$stored" ] || [ "$RECONFIGURE" = true ]; }; then
    if [ -n "$stored" ]; then printf '%s (hidden; Enter keeps the current one; or @/path/to/file): ' "$label" >&2
    else printf '%s (hidden; or @/path/to/file): ' "$label" >&2; fi
    IFS= read -rs typed || true; printf '\n' >&2; typed="$(trim "$typed")"
    case "$typed" in
      @*) read_secret_file "${typed#@}" "$out" || return 1; printf -v "$src" '%s' "file ${typed#@}"; return 0 ;;
      ?*) printf -v "$out" '%s' "$typed"; printf -v "$src" '%s' "typed"; return 0 ;;
    esac
  fi
  if [ -n "$stored" ]; then printf -v "$out" '%s' "$stored"; printf -v "$src" '%s' "kept from $where"; return 0; fi
  if [ "$MODE" = plan ] && [ "$NON_INTERACTIVE" = true ]; then printf -v "$src" '%s' "MISSING: $missing"; return 0; fi
  if [ "$MODE" = plan ]; then printf -v "$src" '%s' "to be typed at the prompt"; return 0; fi
  fail "$missing"; return 1
}

# ------------------------------------------------------------------ files
# env_set FILE KEY VALUE: replace or append KEY='VALUE', keep every other line, write 0600 atomically.
env_set() {
  local file="$1" key="$2" val="$3" tmp line done_=false
  case "$val" in *"'"*|*$'\n'*) fail "value for $key may not contain a single quote or a newline"; return 1 ;; esac
  tmp="$(mktemp "$(dirname "$file")/.env.XXXXXX")"; chmod 600 "$tmp"
  if [ -f "$file" ]; then
    while IFS= read -r line || [ -n "$line" ]; do
      case "$line" in "$key="*) [ "$done_" = true ] && continue; printf "%s='%s'\n" "$key" "$val"; done_=true ;;
                      *) printf '%s\n' "$line" ;; esac
    done < "$file" > "$tmp"
  fi
  [ "$done_" = true ] || printf "%s='%s'\n" "$key" "$val" >> "$tmp"
  mv "$tmp" "$file"; chmod 600 "$file"
}
file_sum() { [ -f "$1" ] && cksum < "$1" | tr -d ' \t' || echo none; }

# write_server_env: the server's settings in server/.env (0600). Other keys stay as they are.
write_server_env() {
  local before after
  mkdir -p "$(dirname "$SERVER_ENV")"
  [ -f "$SERVER_ENV" ] || (umask 077; : > "$SERVER_ENV")
  before="$(file_sum "$SERVER_ENV")"
  local auth_mode=standalone
  [ "$AUTH_PROVIDER" != iht ] || auth_mode=iht
  env_set "$SERVER_ENV" IHO_AUTH_MODE "$auth_mode"
  if [ "$AUTH_PROVIDER" = iht ]; then env_set "$SERVER_ENV" IHO_IHT_ISSUER "$IHT_ISSUER"; fi
  env_set "$SERVER_ENV" IHO_GATEWAY_ISSUER "$GATEWAY_ISSUER"
  env_set "$SERVER_ENV" IHO_GATEWAY_AUDIENCE "$GATEWAY_AUDIENCE"
  env_set "$SERVER_ENV" IHO_GATEWAY_SCOPE "$GATEWAY_SCOPE"
  env_set "$SERVER_ENV" IHO_GATEWAY_JWKS_URL "$GATEWAY_JWKS_URL"
  env_set "$SERVER_ENV" IHO_WRITE_GRANT_PATHS "$WRITE_GRANT_PATHS"
  env_set "$SERVER_ENV" IHO_WRITE_GRANT_DELETES "$WRITE_GRANT_DELETES"
  env_set "$SERVER_ENV" IHO_PUBLIC_URL "$PUBLIC_URL"
  env_set "$SERVER_ENV" IHO_OIDC_PROVIDER "$OIDC_PROVIDER"
  env_set "$SERVER_ENV" IHO_OIDC_ISSUER "$OIDC_ISSUER"
  env_set "$SERVER_ENV" IHO_OIDC_CLIENT_ID "$OIDC_CLIENT_ID"
  env_set "$SERVER_ENV" IHO_OIDC_CLIENT_SECRET "$OIDC_SECRET"
  env_set "$SERVER_ENV" IHO_ALLOWED_DOMAINS "$ALLOWED_DOMAINS"
  env_set "$SERVER_ENV" IHO_ALLOWED_EMAILS "$ALLOWED_EMAILS"
  env_set "$SERVER_ENV" IHO_ADMIN_EMAILS "$ADMIN_EMAILS"
  env_set "$SERVER_ENV" IHO_TRACKER_ADMIN_EMAILS "${TRACKER_ADMIN_EMAILS:-$ADMIN_EMAILS}"
  env_set "$SERVER_ENV" IHO_TRACKER_WEB "$TRACKER_WEB"
  if [ -n "$PERSONAL_AGENTS" ]; then
    env_set "$SERVER_ENV" IHO_PERSONAL_AGENTS "$PERSONAL_AGENTS"
  fi
  if [ -n "$OIDC_TRUST_MISSING_EMAIL_VERIFIED" ]; then
    env_set "$SERVER_ENV" IHO_OIDC_TRUST_MISSING_EMAIL_VERIFIED "$OIDC_TRUST_MISSING_EMAIL_VERIFIED"
  fi
  if [ -n "$SESSION_DAYS" ]; then
    env_set "$SERVER_ENV" IHO_SESSION_DAYS "$SESSION_DAYS"
  fi
  env_set "$SERVER_ENV" IHO_COMPANY_NAME "$COMPANY_NAME"
  if [ -n "$COMPANY_LANGUAGE" ]; then
    env_set "$SERVER_ENV" IHO_COMPANY_LANGUAGE "$COMPANY_LANGUAGE"
  fi
  env_set "$SERVER_ENV" IHO_BACKUP_DIR /backups
  after="$(file_sum "$SERVER_ENV")"
  if [ "$before" = "$after" ]; then ENV_CHANGED=false; ok "server/.env unchanged (0600)"; else ENV_CHANGED=true; ok "server/.env written (0600): $(env_keys "$SERVER_ENV")"; fi
  [ -z "$(env_get "$SERVER_ENV" IHO_DEV_TOKEN)" ] || warn "server/.env still has IHO_DEV_TOKEN from a local try-out; the configured auth mode ignores it, you may delete that line"
}
env_keys() { sed -n "s/^\([A-Za-z_][A-Za-z0-9_]*\)=.*/\1/p" "$1" | tr '\n' ' '; }

write_compose_env() {
  mkdir -p "$STATE_DIR"
  local tmp; tmp="$(mktemp "$STATE_DIR/.compose.XXXXXX")"
  {
    printf 'IHO_IMAGE_TAG=%s\n' "$IMAGE_TAG"
    printf 'IHO_SERVER_ENV=%s\n' "$SERVER_ENV"
    printf 'IHO_STATE_DIR=%s\n' "$STATE_DIR"
    printf 'IHO_LOCAL_PORT=%s\n' "$LOCAL_PORT"
    [ -z "$BACKUP_DIR" ] || printf 'IHO_BACKUP_HOST_DIR=%s\n' "$BACKUP_DIR"
  } > "$tmp"
  chmod 600 "$tmp"; mv "$tmp" "$COMPOSE_ENV"
}

# render_caddyfile: prints the Caddyfile for the answers.
render_caddyfile() {
  printf '# Written by install.sh. Edit the answers in .iho/install.conf and re-run instead.\n{\n'
  [ -z "$ACME_EMAIL" ] || printf '\temail %s\n' "$ACME_EMAIL"
  printf '}\n\n%s {\n' "$IHO_HOSTNAME"
  [ "$CADDY_TLS" = internal ] && printf '\t# test only: a certificate from Caddy'"'"'s own CA, which browsers and claude.ai do not trust\n\ttls internal\n'
  printf '\treverse_proxy iho:8080\n}\n'
}
# write_if_changed FILE (content on stdin, 0644): echoes changed|unchanged
write_if_changed() {
  local file="$1" tmp; mkdir -p "$(dirname "$file")"
  tmp="$(mktemp "$(dirname "$file")/.w.XXXXXX")"; cat > "$tmp"; chmod 644 "$tmp"
  if [ -f "$file" ] && cmp -s "$tmp" "$file"; then rm -f "$tmp"; echo unchanged; else mv "$tmp" "$file"; echo changed; fi
}

# ------------------------------------------------------------------ state
state_set() { mkdir -p "$STATE_DIR"; env_set "$STATE_FILE" "$1" "$2" >/dev/null; }
state_get() { env_get "$STATE_FILE" "$1"; }

CURRENT_STAGE=""
STAGE_T0=0
stage() { # stage NAME "title"
  CURRENT_STAGE="$1"; STAGE_T0="$(now)"; step "$2"
  state_set "STAGE_$1" running
}
stage_done() {
  local secs=$(( $(now) - STAGE_T0 ))
  state_set "STAGE_$CURRENT_STAGE" done; state_set "SECONDS_$CURRENT_STAGE" "$secs"
  TIMINGS="${TIMINGS:-}$CURRENT_STAGE ${secs}s, "
  CURRENT_STAGE=""
}
on_exit() {
  local rc=$?
  if [ "$rc" -ne 0 ] && [ -n "$CURRENT_STAGE" ] && [ -d "$STATE_DIR" ]; then
    state_set "STAGE_$CURRENT_STAGE" failed; state_set STATUS failed; state_set FAILED_STAGE "$CURRENT_STAGE"
    fail "stage $CURRENT_STAGE failed. Fix the cause above and run ./install.sh again: it continues from what exists."
  fi
}

# ------------------------------------------------------------------ docker
# plain_env_file SRC: a copy of SRC for `docker run --env-file`, which keeps quotes as part of a value (Compose, which
# runs the server, strips them). env_set writes KEY='VALUE' and refuses a quote or a newline in VALUE, so dropping the
# outer pair is exact. The copy holds secrets: 0600 (mktemp), and the caller removes it.
plain_env_file() {
  local out
  out="$(mktemp "${TMPDIR:-/tmp}/iho-env.XXXXXX")" || return 1
  if ! sed -E "s/^([A-Za-z_][A-Za-z0-9_]*)='(.*)'\$/\1=\2/" "$1" > "$out"; then rm -f "$out"; return 1; fi
  printf '%s' "$out"
}
dc() { # docker compose for this install, with the HTTPS profile
  docker compose -f "$COMPOSE_FILE" --env-file "$COMPOSE_ENV" --profile "$HTTPS_MODE" "$@"
}
container_running() { [ "$(docker inspect -f '{{.State.Running}}' "$1" 2>/dev/null || true)" = true ]; }
docker_rootless() { docker info -f '{{.SecurityOptions}}' 2>/dev/null | grep rootless >/dev/null; }
port_busy() { # port_busy PORT: is something listening on it (any address)?
  if have ss; then ss -Hltn 2>/dev/null | awk '{print $4}' | grep -E "[:.]$1\$" >/dev/null
  else (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; fi
}
# ------------------------------------------------------------------ disk
docker_root() { # where Docker keeps images and build cache: the disk the preflight measures
  local r; r="$(docker info -f '{{.DockerRootDir}}' 2>/dev/null || echo /)"; [ -d "$r" ] || r="$HOME"; printf '%s' "$r"
}
kb_free() { df -Pk "$1" 2>/dev/null | awk 'NR==2 {print $4}'; }
gib() { awk -v k="$1" 'BEGIN { printf "%.1f", k / 1048576 }'; }
# prune_disk [all]: give Docker's disk back without touching what runs or holds data.
# Every image build leaves BuildKit cache behind until something prunes it: on a 20 GiB hosted
# machine it reached 9.4 GB after a few updates and the next update stopped at the preflight. This
# removes the unused build cache ("all": also the cache of the current image, so the next build
# starts cold), iho-server tags other than the running one, this checkout's and the rollback one
# (LAST/PREVIOUS_IMAGE_TAG), and untagged images of this product (label org.inhouseos.commit).
# Volumes, containers and other products' images (iha-server, caddy, cloudflared) are never touched,
# and an image a container still uses is never removed. Logs what it freed. Never fails.
prune_disk() {
  local all="${1:-}" root before after freed keep t
  have docker || return 0
  root="$(docker_root)"; before="$(kb_free "$root")"
  if [ "$all" = all ]; then docker builder prune -af >/dev/null 2>&1 || true
  else docker builder prune -f >/dev/null 2>&1 || true; fi
  keep=" $(docker inspect -f '{{.Config.Image}}' iho 2>/dev/null || true) $IMAGE_REPO:${IMAGE_TAG:-} "
  keep="$keep $IMAGE_REPO:$(state_get LAST_IMAGE_TAG) $IMAGE_REPO:$(state_get PREVIOUS_IMAGE_TAG) "
  for t in $(docker images "$IMAGE_REPO" --format '{{.Tag}}' 2>/dev/null || true); do
    case "$t" in '<none>'|'') continue ;; esac
    case "$keep" in *" $IMAGE_REPO:$t "*) continue ;; esac
    docker rmi "$IMAGE_REPO:$t" >/dev/null 2>&1 || true
  done
  docker image prune -f --filter label=org.inhouseos.commit >/dev/null 2>&1 || true
  after="$(kb_free "$root")"
  if [ -n "$before" ] && [ -n "$after" ]; then
    freed=$(( after > before ? (after - before) / 1024 : 0 ))
    log "pruned the build cache$( [ "$all" = all ] && echo ' (all of it)') and old $IMAGE_REPO images: freed $freed MiB; $(gib "$after") GiB free for Docker in $root"
  fi
}

commit_sha() {
  local sha
  sha="$(git -C "$IHO_ROOT" rev-parse HEAD 2>/dev/null || true)"
  [ -n "$sha" ] || { echo unknown; return; }
  # local edits to tracked files make another image: say so in the tag and in /health
  [ -z "$(git -C "$IHO_ROOT" status --porcelain --untracked-files=no 2>/dev/null)" ] || sha="$sha-dirty"
  echo "$sha"
}

# ------------------------------------------------------------------ preflight
PRE_ERRS=0
pre_fail() { fail "$*"; PRE_ERRS=$((PRE_ERRS + 1)); }
preflight() {
  local c free_kb mem_kb root ip ips start
  PRE_ERRS=0
  [ "$(uname -s)" = Linux ] || warn "this installer is for a Linux server; $(uname -s) is not tested"
  for c in docker curl python3; do have "$c" || pre_fail "$c is not installed"; done
  have git || warn "git is not installed: the commit in /health will say unknown and --apply cannot pull"
  if have docker; then
    if ! docker info >/dev/null 2>&1; then
      pre_fail "Docker is installed but this user cannot reach it (start Docker, or add the user to the docker group, or install rootless Docker)"
    else
      docker compose version >/dev/null 2>&1 && ok "Docker $(docker version -f '{{.Server.Version}}' 2>/dev/null) with Compose $(docker compose version --short 2>/dev/null)$(docker_rootless && echo ', rootless')" \
        || pre_fail "Docker Compose v2 is missing (the docker compose plugin)"
      root="$(docker_root)"; free_kb="$(kb_free "$root")"
      # short of space: old build cache is the usual cause; prune it before failing (not in --plan)
      if [ -n "$free_kb" ] && [ "$free_kb" -lt 5242880 ] && [ "${MODE:-}" != plan ]; then
        warn "only $(gib "$free_kb") GiB free for Docker in $root; pruning the build cache and old $IMAGE_REPO images first"
        prune_disk; free_kb="$(kb_free "$root")"
        if [ -n "$free_kb" ] && [ "$free_kb" -lt 5242880 ]; then prune_disk all; free_kb="$(kb_free "$root")"; fi
      fi
      if [ -n "$free_kb" ]; then
        if [ "$free_kb" -lt 5242880 ]; then pre_fail "only $((free_kb / 1048576)) GiB free for Docker in $root; needs 5 GiB (build cache already pruned: grow the disk)"
        else ok "disk: $((free_kb / 1048576)) GiB free for Docker"; fi
      fi
      if docker_rootless && have loginctl && [ "$(loginctl show-user "$(id -un)" -p Linger --value 2>/dev/null || echo yes)" = no ]; then
        warn "rootless Docker without linger: the server stops when you log out and does not start after a reboot. Run once, as an admin:"
        log "  sudo loginctl enable-linger $(id -un)"
      fi
      if [ "$HTTPS_MODE" = caddy ] && docker_rootless; then
        start="$(cat /proc/sys/net/ipv4/ip_unprivileged_port_start 2>/dev/null || echo 1024)"
        if [ "$start" -gt 80 ]; then
          pre_fail "rootless Docker cannot publish ports 80 and 443 (ip_unprivileged_port_start=$start). Run once, as an admin:"
          log "  echo 'net.ipv4.ip_unprivileged_port_start=80' | sudo tee /etc/sysctl.d/99-iho-ports.conf && sudo sysctl --system"
        fi
      fi
    fi
  fi
  if [ -r /proc/meminfo ]; then
    mem_kb="$(awk '/^MemTotal:/ {print $2}' /proc/meminfo)"
    [ "$mem_kb" -ge 900000 ] || pre_fail "$((mem_kb / 1024)) MiB of memory; needs 1 GiB"
  fi
  if [ "$HTTPS_MODE" = caddy ]; then
    for c in 80 443; do
      if port_busy "$c" && ! container_running iho-caddy; then pre_fail "port $c is in use by something else; Caddy needs 80 and 443"; fi
    done
  fi
  if port_busy "$LOCAL_PORT" && ! container_running iho; then pre_fail "127.0.0.1:$LOCAL_PORT is in use; set LOCAL_PORT to a free port"; fi
  # the sign-in provider must answer its discovery document: catches a wrong issuer early
  if [ -n "$OIDC_ISSUER" ] && have curl; then
    local disco; disco="$(curl -fsS --max-time 10 "$OIDC_ISSUER/.well-known/openid-configuration" 2>/dev/null || true)"
    if ! printf '%s' "$disco" | grep '"authorization_endpoint"' >/dev/null; then
      pre_fail "$OIDC_ISSUER/.well-known/openid-configuration does not answer (wrong issuer, or no internet)"
    # each key on its own test: providers such as Google send the document across many lines
    elif [ "$AUTH_PROVIDER" != iht ] && ! { printf '%s' "$disco" | grep -q '"token_endpoint"' &&
                                            printf '%s' "$disco" | grep -q '"userinfo_endpoint"'; }; then
      pre_fail "$OIDC_ISSUER has no token_endpoint or userinfo_endpoint; the server reads the person's e-mail from userinfo"
    else ok "sign-in provider answers: $OIDC_ISSUER"; fi
  fi
  if [ "$HTTPS_MODE" = caddy ] && [ "$CADDY_TLS" = acme ] && [ "$SKIP_DNS_CHECK" != true ]; then
    ips="$(getent ahostsv4 "$IHO_HOSTNAME" 2>/dev/null | awk '{print $1}' | sort -u | tr '\n' ' ' || true)"
    ip="$(curl -fsS --max-time 10 https://checkip.amazonaws.com 2>/dev/null | tr -d '[:space:]' || true)"
    if [ -z "$ips" ]; then pre_fail "$IHO_HOSTNAME does not resolve yet. Create a DNS A record: $IHO_HOSTNAME -> ${ip:-<the public IP of this machine>}"
    elif [ -z "$ip" ]; then warn "could not learn this machine's public IP; $IHO_HOSTNAME resolves to $ips"
    elif ! printf ' %s ' "$ips" | grep -q " $ip "; then
      pre_fail "$IHO_HOSTNAME resolves to $ips but this machine's public IP is $ip. Point the A record at $ip (behind a load balancer or NAT that forwards 80 and 443 here, set SKIP_DNS_CHECK=true)"
    else ok "DNS: $IHO_HOSTNAME -> $ip (this machine); ports 80 and 443 must be open to the internet for the certificate"; fi
  fi
  [ "$PRE_ERRS" -eq 0 ]
}

# ------------------------------------------------------------------ interactive
ask() { # ask VAR "question" default
  local var="$1" q="$2" def="$3" ans
  if [ -n "$def" ]; then printf '%s [%s]: ' "$q" "$def" >&2; else printf '%s: ' "$q" >&2; fi
  IFS= read -r ans || ans=""
  ans="$(trim "$ans")"; [ -n "$ans" ] || ans="$def"
  printf -v "$var" '%s' "$ans"
}
interactive_conf() {
  _out ""; _out "InHouseOS server install. Answers are saved in .iho/install.conf (no secrets)."; _out ""
  ask IHO_HOSTNAME "Public name of the server (optional for local mode, e.g. os.example.com)" "$IHO_HOSTNAME"
  _out "HTTPS: 'caddy' when this machine has a public IP and the name points to it (free Let's Encrypt certificate);"
  _out "       'tunnel' when it has no public IP (Cloudflare Tunnel; you need a Cloudflare account with the domain)."
  _out "       'local' publishes loopback only; HTTPS provided elsewhere (behind iht or a test VM)."
  ask HTTPS_MODE "HTTPS (caddy, tunnel or local: behind iht / test VM)" "$HTTPS_MODE"
  [ "$HTTPS_MODE" != local ] || ask PUBLIC_URL "Public base URL (optional; defaults to loopback)" "$PUBLIC_URL"
  ask ADMIN_EMAILS "Admin e-mail(s), comma separated" "$ADMIN_EMAILS"
  [ "$HTTPS_MODE" != caddy ] || ask ACME_EMAIL "E-mail for certificate notices" "${ACME_EMAIL:-${ADMIN_EMAILS%%,*}}"
  ask AUTH_PROVIDER "How people sign in (google, oidc for another provider, iht for hosted access)" "$AUTH_PROVIDER"
  case "$(lower "$AUTH_PROVIDER")" in
    iht) ask IHT_ISSUER "iht issuer" "$IHT_ISSUER" ;;
    oidc) ask OIDC_ISSUER "Issuer URL of the provider" "$OIDC_ISSUER" ;;
  esac
  case "$(lower "$AUTH_PROVIDER")" in
    iht) : ;;
    google) _out ""; print_guide "$(lower "$AUTH_PROVIDER")" "$(lower "$IHO_HOSTNAME")"; _out "" ;;
    *) _out "Create a web (confidential) client with redirect URI https://$(lower "$IHO_HOSTNAME")/oauth/callback and scopes openid email profile." ;;
  esac
  [ "$(lower "$AUTH_PROVIDER")" = iht ] || ask OIDC_CLIENT_ID "Client ID of the login app" "$OIDC_CLIENT_ID"
  ask GATEWAY_ISSUER "Your own MCP gateway's HTTPS issuer (optional; empty leaves the provider door off)" "$GATEWAY_ISSUER"
  if [ -n "$(trim "$GATEWAY_ISSUER")" ]; then
    ask GATEWAY_AUDIENCE "Gateway audience for this instance" "$GATEWAY_AUDIENCE"
    ask GATEWAY_SCOPE "Gateway scope for this instance" "$GATEWAY_SCOPE"
    ask GATEWAY_JWKS_URL "Gateway JWKS URL (optional; default <issuer>/.well-known/jwks.json)" "$GATEWAY_JWKS_URL"
  fi
  # secrets are asked at the hidden prompt (or @/path), not taken from a file named in old answers
  OIDC_CLIENT_SECRET_FILE=""; TUNNEL_TOKEN_FILE=""
  ask ALLOWED_DOMAINS "E-mail domain(s) allowed to sign in" "${ALLOWED_DOMAINS:-$(printf '%s' "${ADMIN_EMAILS%%,*}" | sed 's/.*@//')}"
  ask ALLOWED_EMAILS "Invited e-mails from other domains (optional)" "$ALLOWED_EMAILS"
  ask COMPANY_NAME "Company name" "$COMPANY_NAME"
  ask BACKUP_DIR "Folder for daily snapshots" "$BACKUP_DIR"
}

# ------------------------------------------------------------------ guides
print_guide() { # print_guide google HOST
  local host="${2:-<your host>}"
  case "$1" in
    google) cat >&2 <<EOF
Create the login app in Google Cloud (about 5 minutes, as a Google Workspace admin or project owner):
  1. https://console.cloud.google.com/ > pick or create a project for InHouseOS.
  2. APIs & Services > OAuth consent screen (Google Auth Platform > Branding/Audience):
     app name "InHouseOS", support e-mail yours, Audience: Internal (only your Workspace).
  3. Data access / Scopes: openid, .../auth/userinfo.email, .../auth/userinfo.profile. Nothing else.
  4. Clients (Credentials) > Create client > OAuth client ID > Application type: Web application.
     Name "InHouseOS server". Authorized redirect URIs: https://$host/oauth/callback
     (exactly that; no JavaScript origins needed).
  5. Create. Copy the Client ID into the installer. The Client secret: type it into the installer's
     hidden prompt, or save it in a file on the server (e.g. ~/iho-client-secret, chmod 600) and give
     the installer the path. The JSON Google offers to download works as that file too (chmod 600).
     Never paste it in a chat.
Only Workspace accounts of the allowed domains get in: a personal Gmail fails even if invited.
EOF
    ;;
    *) die "guide: google" ;;
  esac
}

# ------------------------------------------------------------------ plan
print_plan() {
  local backups="Docker volume iho_iho-backups"
  [ -z "$BACKUP_DIR" ] || backups="$BACKUP_DIR (made writable by the container's uid 10001)"
  step "Plan"
  log "public URL        : $PUBLIC_URL   (MCP: $PUBLIC_URL/mcp)"
  if [ "$HTTPS_MODE" = local ]; then
    if local_reachable; then log "local mode        : behind your HTTPS proxy at $PUBLIC_URL"
    else log "local mode        : claude.ai cannot reach $PUBLIC_URL; put an HTTPS proxy in front and set PUBLIC_URL to it"; fi
  fi
  case "$HTTPS_MODE" in
    caddy) log "HTTPS             : Caddy on ports 80 and 443, certificate $( [ "$CADDY_TLS" = acme ] && echo "from Let's Encrypt" || echo "from Caddy's internal CA (TEST ONLY: claude.ai will not trust it)")" ;;
    local) log "HTTPS             : provided elsewhere; server published only on 127.0.0.1:$LOCAL_PORT; no Caddy or tunnel" ;;
    tunnel) log "HTTPS             : Cloudflare Tunnel (token: ${TUNNEL_SOURCE:-?}); in Cloudflare, route $IHO_HOSTNAME to http://iho:8080" ;;
  esac
  if [ "$AUTH_PROVIDER" = iht ]; then
    log "sign-in           : iht only ($IHT_ISSUER); no instance login app; connect claude.ai through the iht"
    [ "$TRACKER_WEB" = false ] || log "tracker sign-in   : at $IHT_ISSUER, client $OIDC_CLIENT_ID, secret ${SECRET_SOURCE:-?}, return $REDIRECT_URI"
  else
    log "sign-in           : $AUTH_PROVIDER ($OIDC_ISSUER), client $OIDC_CLIENT_ID, secret ${SECRET_SOURCE:-?}"
    log "redirect URI      : $REDIRECT_URI   (must be registered in the login app)"
    [ "$OIDC_TRUST_MISSING_EMAIL_VERIFIED" != true ] || log "email_verified    : a login without the claim is accepted (OIDC_TRUST_MISSING_EMAIL_VERIFIED=true)"
  fi
  log "who signs in      : domains ${ALLOWED_DOMAINS:-none}${ALLOWED_EMAILS:+, invited $ALLOWED_EMAILS}"
  case "$SESSION_DAYS" in
    "") ;;
    0) log "sign-in lasts     : until the person is deactivated (SESSION_DAYS=0)" ;;
    *) log "sign-in lasts     : $SESSION_DAYS days, then the person signs in with the provider again" ;;
  esac
  if [ -n "$GATEWAY_ISSUER" ]; then
    log "MCP gateway       : $GATEWAY_ISSUER; audience $GATEWAY_AUDIENCE; scope $GATEWAY_SCOPE${GATEWAY_JWKS_URL:+; keys $GATEWAY_JWKS_URL}"
    log "provider door     : $PUBLIC_URL/api/internal/mcp/v1 (must bypass any SSO proxy; /mcp unchanged)"
  else
    log "MCP gateway       : off"
  fi
  [ -z "$WRITE_GRANT_PATHS$( [ "$WRITE_GRANT_DELETES" = false ] && echo x)" ] || log "write grants      : paths ${WRITE_GRANT_PATHS:-any}; deletes $WRITE_GRANT_DELETES"
  log "admins            : $ADMIN_EMAILS"
  [ -z "$TRACKER_ADMIN_EMAILS" ] || log "tracker admins    : $TRACKER_ADMIN_EMAILS (see every action and decision)"
  [ "$TRACKER_WEB" != true ] || log "tracker screens   : $PUBLIC_URL/ (board, /ol/N, /d/N, /p, /team; sign-in with $( [ "$AUTH_PROVIDER" = iht ] && echo "iht" || echo "the login app"))"
  log "image             : $IMAGE_REPO:$IMAGE_TAG (built from this checkout, commit $COMMIT)"
  log "data              : Docker volume iho_iho-data (/data); snapshots daily to $backups"
  log "files             : server/.env (0600), .iho/ (answers, state$( [ "$HTTPS_MODE" = caddy ] && echo ', Caddyfile' || { [ "$HTTPS_MODE" != tunnel ] || echo ', tunnel.env 0600'; }))"
}

# ------------------------------------------------------------------ stages
# Link only to an unmodified public release. Operators of forks set IHO_SOURCE_URL in server/.env.
release_source_url() {
  local repo=github.com/InHouse-Technology/inhouseos remote
  [[ "$COMMIT" =~ ^[a-f0-9]{40}$ ]] || return 0
  remote="$(git -C "$IHO_ROOT" remote get-url origin 2>/dev/null)" || return 0
  case "${remote%.git}" in
    "https://$repo"|"git@github.com:InHouse-Technology/inhouseos") ;;
    *) return 0 ;;
  esac
  git -C "$IHO_ROOT" merge-base --is-ancestor "$COMMIT" origin/main 2>/dev/null || return 0
  [ -z "$(git -C "$IHO_ROOT" ls-files --others --exclude-standard -- server/src)" ] || return 0
  echo "https://$repo/tree/$COMMIT"
}

build_image() {
  if docker image inspect "$IMAGE_REPO:$IMAGE_TAG" >/dev/null 2>&1 && [ "${COMMIT%-dirty}" = "$COMMIT" ]; then
    ok "image $IMAGE_REPO:$IMAGE_TAG exists"; return 0
  fi
  log "building $IMAGE_REPO:$IMAGE_TAG (first time: a few minutes)"
  local source_url
  source_url="$(release_source_url)"
  docker build -q --build-arg "IHO_SOURCE_URL=$source_url" --build-arg "GIT_COMMIT_SHA=$COMMIT" --label "org.inhouseos.commit=$COMMIT" \
    -t "$IMAGE_REPO:$IMAGE_TAG" "$IHO_ROOT/server" >/dev/null
  ok "image $IMAGE_REPO:$IMAGE_TAG built"
}

prepare_backup_dir() {
  [ -n "$BACKUP_DIR" ] || return 0
  mkdir -p "$BACKUP_DIR"
  # the server runs as uid 10001; root inside a throwaway container hands it the folder
  # (works with rootful and rootless Docker, no sudo on the host)
  # group: the installing user's, so it can read and copy the snapshots (under rootless Docker the
  # container's gid 0 is that user's group on the host)
  local gid; if docker_rootless; then gid=0; else gid="$(id -g)"; fi
  quiet docker run --rm --user 0 --entrypoint sh -v "$BACKUP_DIR:/backups" "$IMAGE_REPO:$IMAGE_TAG" \
    -c "chown 10001:$gid /backups && chmod 750 /backups"
  ok "snapshot folder $BACKUP_DIR ready"
}

wait_health() { # wait_health SECONDS: until /health on loopback says ok
  local deadline=$(( $(now) + $1 ))
  while [ "$(now)" -lt "$deadline" ]; do
    curl -fsS --max-time 3 "http://127.0.0.1:$LOCAL_PORT/health" 2>/dev/null | grep '"status":"ok"' >/dev/null && return 0
    sleep 2
  done
  return 1
}

start_server() {
  quiet dc up -d iho
  if wait_health 90; then ok "iho-server healthy on 127.0.0.1:$LOCAL_PORT"
  else fail "iho-server did not become healthy; its last log lines:"; docker logs --tail 30 iho >&2 || true; return 1; fi
}

caddy_ca() { echo "$STATE_DIR/caddy-root.crt"; }
https_curl() { # https_curl PATH [curl args...]: through the HTTPS front, certificate verified, never -k
  local path="$1"; shift
  if [ "$HTTPS_MODE" = caddy ]; then
    if [ "$CADDY_TLS" = internal ]; then
      curl -sS --max-time 10 --cacert "$(caddy_ca)" --resolve "$IHO_HOSTNAME:443:127.0.0.1" "$@" "$PUBLIC_URL$path"
    else
      curl -sS --max-time 10 --resolve "$IHO_HOSTNAME:443:127.0.0.1" "$@" "$PUBLIC_URL$path"
    fi
  else
    curl -sS --max-time 10 "$@" "$PUBLIC_URL$path"
  fi
}

start_https() {
  local changed deadline logs
  if [ "$HTTPS_MODE" = local ]; then
    docker rm -f iho-caddy iho-cloudflared >/dev/null 2>&1 || true
    rm -f "$TUNNEL_ENV"
    quiet dc up -d iho
    ok "local mode: only 127.0.0.1:$LOCAL_PORT; HTTPS provided elsewhere"
    return 0
  fi
  if [ "$HTTPS_MODE" = caddy ]; then
    changed="$(render_caddyfile | write_if_changed "$CADDY_DIR/Caddyfile")"
    rm -f "$TUNNEL_ENV"
    docker rm -f iho-cloudflared >/dev/null 2>&1 || true
    quiet dc up -d
    if [ "$changed" = changed ] && container_running iho-caddy; then
      docker exec iho-caddy caddy reload --config /etc/caddy/Caddyfile >/dev/null 2>&1 || docker restart iho-caddy >/dev/null
    fi
    ok "Caddy up (Caddyfile $changed)"
    deadline=$(( $(now) + 180 ))
    while [ "$(now)" -lt "$deadline" ]; do
      if [ "$CADDY_TLS" = internal ]; then
        docker exec iho-caddy cat /data/caddy/pki/authorities/local/root.crt > "$(caddy_ca).tmp" 2>/dev/null \
          && mv "$(caddy_ca).tmp" "$(caddy_ca)" || rm -f "$(caddy_ca).tmp"
      fi
      if https_curl /health -f -o /dev/null 2>/dev/null; then ok "HTTPS answers with a valid certificate for $IHO_HOSTNAME"; return 0; fi
      sleep 3
    done
    fail "no valid certificate for $IHO_HOSTNAME after 3 minutes. Caddy says:"
    docker logs --tail 15 iho-caddy 2>&1 | grep -iE 'error|challenge|certificate' | tail -8 >&2 || true
    log "Usual causes: ports 80 and 443 closed to the internet (cloud firewall or security group), or the DNS record points elsewhere."
    return 1
  fi
  # tunnel: the token goes to .iho/tunnel.env (0600), read only by cloudflared
  if [ -n "$TUNNEL_TOKEN" ] && [ "$(env_get "$TUNNEL_ENV" TUNNEL_TOKEN)" != "$TUNNEL_TOKEN" ]; then
    (umask 077; : > "$TUNNEL_ENV.tmp"); env_set "$TUNNEL_ENV.tmp" TUNNEL_TOKEN "$TUNNEL_TOKEN"; mv "$TUNNEL_ENV.tmp" "$TUNNEL_ENV"
    ok ".iho/tunnel.env written (0600)"
  fi
  docker rm -f iho-caddy >/dev/null 2>&1 || true
  quiet dc up -d
  deadline=$(( $(now) + 60 ))
  # Read the logs whole, then match: `docker logs | grep -q` fails under pipefail when grep
  # exits on the first match while docker logs is still writing (SIGPIPE), even with the
  # tunnel connected. That made updates stop at this stage at random.
  while :; do
    logs="$(docker logs iho-cloudflared 2>&1 || true)"
    case "$logs" in *'Registered tunnel connection'*) break ;; esac
    if printf '%s\n' "$logs" | grep -iE 'Failed to get tunnel|Unauthorized|invalid token' >/dev/null; then
      fail "Cloudflare refused the tunnel token (the tunnel was deleted, or the token is from another one). Copy it again from Zero Trust > Networks > Tunnels and re-run."
      return 1
    fi
    [ "$(now)" -lt "$deadline" ] || { fail "the tunnel did not connect to Cloudflare; cloudflared says:"; docker logs --tail 10 iho-cloudflared 2>&1 | sed 's/eyJ[A-Za-z0-9+/=_-]*/<token>/g' >&2; return 1; }
    sleep 2
  done
  ok "tunnel connected to Cloudflare"
  deadline=$(( $(now) + 60 ))
  until https_curl /health -f -o /dev/null 2>/dev/null; do
    [ "$(now)" -lt "$deadline" ] || { fail "$PUBLIC_URL/health does not answer through the tunnel"; log "In Cloudflare Zero Trust > Networks > Tunnels > your tunnel > Public hostnames: add $IHO_HOSTNAME with service http://iho:8080 , then run ./install.sh again."; return 1; }
    sleep 3
  done
  ok "HTTPS answers through Cloudflare for $IHO_HOSTNAME"
}

# ------------------------------------------------------------------ smoke tests
SMOKE_PASS=0; SMOKE_FAIL=0
check() { # check "name" command...
  local name="$1"; shift
  if "$@"; then ok "smoke: $name"; SMOKE_PASS=$((SMOKE_PASS + 1)); else fail "smoke: $name"; SMOKE_FAIL=$((SMOKE_FAIL + 1)); fi
}
json_field() { # json_field EXPR (stdin JSON): prints d<EXPR>, empty on any error
  python3 -c 'import json,sys
try:
    d = json.load(sys.stdin); print(eval("d" + sys.argv[1]))
except Exception:
    pass' "$1"
}
s_local_health() { [ "$(curl -fsS --max-time 5 "http://127.0.0.1:$LOCAL_PORT/health" | json_field '["status"]')" = ok ]; }
s_public_health() {
  local body sha; body="$(https_curl /health -f)" || return 1
  sha="$(printf '%s' "$body" | json_field '["commit_sha"]')"
  [ "$(printf '%s' "$body" | json_field '["status"]')" = ok ] || return 1
  [ "$sha" = "$COMMIT" ] || { log "/health says commit $sha, this checkout is $COMMIT"; return 1; }
}
s_iht_health() {
  local body; body="$(https_curl /health -f)" || return 1
  [ "$(printf '%s' "$body" | json_field '["auth_mode"]')" = iht ] \
    && [ "$(printf '%s' "$body" | json_field '["iht"]')" = True ]
}
s_as_metadata() {
  local body; body="$(https_curl /.well-known/oauth-authorization-server -f)" || return 1
  [ "$(printf '%s' "$body" | json_field '["issuer"]')" = "$PUBLIC_URL/" ] \
    && [ "$(printf '%s' "$body" | json_field '["authorization_endpoint"]')" = "$PUBLIC_URL/authorize" ] \
    && [ "$(printf '%s' "$body" | json_field '["registration_endpoint"]')" = "$PUBLIC_URL/register" ]
}
s_pr_metadata() {
  [ "$(https_curl /.well-known/oauth-protected-resource/mcp -f | json_field '["resource"]')" = "$PUBLIC_URL/mcp" ]
}
s_mcp_401() {
  local out code
  out="$(https_curl /mcp -o /dev/null -D - -X POST -H 'Content-Type: application/json' \
    -H 'Accept: application/json, text/event-stream' -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}')" || return 1
  code="$(printf '%s' "$out" | awk 'NR==1 {print $2}')"
  [ "$code" = 401 ] && printf '%s' "$out" | grep -qi "resource_metadata=\"$PUBLIC_URL/.well-known/oauth-protected-resource/mcp\""
}
# the gateway door answers a provider JSON 401 without a token (and not an SSO page)
s_gateway_401() {
  local out code body
  out="$(https_curl /api/internal/mcp/v1/tools -w '\n%{http_code}')" || return 1
  code="${out##*$'\n'}"; body="${out%$'\n'*}"
  [ "$code" = 401 ] || return 1
  printf '%s' "$body" | python3 -c '
import json, sys
try:
    error = json.load(sys.stdin)["error"]
    assert isinstance(error["code"], str) and error["code"]
    assert isinstance(error["message"], str) and error["message"]
except (ValueError, KeyError, TypeError, AssertionError):
    sys.exit(1)
'
}
# what claude.ai does first: register itself (DCR), then send the person to sign in
s_signin_path() {
  local cid loc auth_ep
  cid="$(https_curl /register -f -X POST -H 'Content-Type: application/json' -d "{\"client_name\":\"$SMOKE_CLIENT_NAME\",\"redirect_uris\":[\"$CLAUDE_REDIRECT\"],\"token_endpoint_auth_method\":\"none\",\"grant_types\":[\"authorization_code\",\"refresh_token\"],\"response_types\":[\"code\"]}" | json_field '["client_id"]')"
  [ -n "$cid" ] || { log "/register did not return a client_id"; return 1; }
  loc="$(https_curl "/authorize?response_type=code&client_id=$cid&redirect_uri=$(printf '%s' "$CLAUDE_REDIRECT" | sed 's/:/%3A/g; s#/#%2F#g')&state=smoke&code_challenge=E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM&code_challenge_method=S256" -o /dev/null -D - | tr -d '\r' | sed -n 's/^[Ll]ocation: //p')"
  auth_ep="$(curl -fsS --max-time 10 "$OIDC_ISSUER/.well-known/openid-configuration" | json_field '["authorization_endpoint"]')"
  case "$loc" in "$auth_ep?"*) ;; *) log "/authorize did not send the person to $auth_ep"; return 1 ;; esac
  printf '%s' "$loc" | grep -q "client_id=$OIDC_CLIENT_ID" \
    && printf '%s' "$loc" | grep -q "redirect_uri=$(printf '%s' "$REDIRECT_URI" | sed 's/:/%3A/g; s#/#%2F#g')"
}
# the tracker's screens send the browser to the login provider with this instance's client
s_tracker_login() {
  local loc auth_ep
  loc="$(https_curl "/login?next=%2F" -o /dev/null -D - | tr -d '\r' | sed -n 's/^[Ll]ocation: //p')"
  auth_ep="$(curl -fsS --max-time 10 "$OIDC_ISSUER/.well-known/openid-configuration" | json_field '["authorization_endpoint"]')"
  case "$loc" in "$auth_ep?"*) ;; *) log "/login did not send the browser to $auth_ep"; return 1 ;; esac
  printf '%s' "$loc" | grep -q "client_id=$OIDC_CLIENT_ID" \
    && printf '%s' "$loc" | grep -q "redirect_uri=$(printf '%s' "$REDIRECT_URI" | sed 's/:/%3A/g; s#/#%2F#g')"
}
s_backup() {
  local deadline=$(( $(now) + 60 )) v
  while [ "$(now)" -lt "$deadline" ]; do
    v="$(curl -fsS --max-time 5 "http://127.0.0.1:$LOCAL_PORT/health" | json_field '["backup"]["ok"]')"
    [ "$v" = True ] && return 0
    [ "$v" = False ] && { log "backup error: $(curl -fsS "http://127.0.0.1:$LOCAL_PORT/health" | json_field '["backup"]["error"]')"; return 1; }
    sleep 2
  done
  return 1
}
s_internet() { curl -fsS --max-time 10 -o /dev/null "$PUBLIC_URL/health" 2>/dev/null; }
run_smoke() {
  SMOKE_PASS=0; SMOKE_FAIL=0
  check "/health on 127.0.0.1:$LOCAL_PORT" s_local_health
  check "/health at $PUBLIC_URL, configured transport, commit ${COMMIT:0:12}" s_public_health
  if [ "$AUTH_PROVIDER" = iht ]; then
    check "/health reports iht auth mode and iht enabled" s_iht_health
  else
    check "OAuth metadata names $PUBLIC_URL" s_as_metadata
  fi
  check "protected resource metadata names $PUBLIC_URL/mcp" s_pr_metadata
  check "POST /mcp without a token is 401 and points to the metadata" s_mcp_401
  [ -z "$GATEWAY_ISSUER" ] || check "GET /api/internal/mcp/v1/tools without a token is 401 with a provider error" s_gateway_401
  [ "$AUTH_PROVIDER" = iht ] || check "an agent registers (DCR) and /authorize sends it to $AUTH_PROVIDER with $REDIRECT_URI" s_signin_path
  [ "$TRACKER_WEB" = false ] || check "the tracker's /login sends the browser to $OIDC_ISSUER with $REDIRECT_URI" s_tracker_login
  check "first snapshot written (backup.ok)" s_backup
  if [ "$HTTPS_MODE" = caddy ]; then
    if [ "$CADDY_TLS" = internal ]; then log "skipped: the path from the internet (CADDY_TLS=internal is a local test)"
    elif s_internet; then ok "smoke: $PUBLIC_URL answers from the internet path"
    else warn "$PUBLIC_URL did not answer through its public address from this machine (some clouds do not loop back); check it from your own computer"; fi
  fi
  _out "smoke tests: $SMOKE_PASS passed, $SMOKE_FAIL failed"
  [ "$SMOKE_FAIL" -eq 0 ]
}

# ------------------------------------------------------------------ status
cmd_status() {
  local health running img cert="" json="$1"
  load_saved || die "not installed here (no .iho/install.conf). Run ./install.sh"
  health="$(curl -fsS --max-time 5 "http://127.0.0.1:$LOCAL_PORT/health" 2>/dev/null || true)"
  running="$(docker ps --filter label=com.docker.compose.project=iho --format '{{.Names}}: {{.Status}}' 2>/dev/null | paste -sd ';' - || true)"
  if [ "$HTTPS_MODE" = caddy ] && [ "$CADDY_TLS" = acme ] && have openssl; then
    cert="$(echo | openssl s_client -connect 127.0.0.1:443 -servername "$IHO_HOSTNAME" 2>/dev/null | openssl x509 -noout -enddate 2>/dev/null | sed 's/notAfter=//' || true)"
  fi
  img="$(docker inspect -f '{{.Config.Image}}' iho 2>/dev/null || true)"
  if [ "$json" = true ]; then
    STATUS_HEALTH="$health" python3 - "$STATE_FILE" "$PUBLIC_URL" "$HTTPS_MODE" "$img" "$(commit_sha)" "$running" "$cert" "$AUTH_PROVIDER" "$IHT_ISSUER" "$GATEWAY_ISSUER" "$GATEWAY_AUDIENCE" "$GATEWAY_SCOPE" <<'PY'
import json, os, sys
state = {}
for line in open(sys.argv[1]) if os.path.exists(sys.argv[1]) else []:
    if "=" in line:
        k, v = line.rstrip("\n").split("=", 1)
        state[k] = v.strip("'")
try:
    health = json.loads(os.environ.get("STATUS_HEALTH") or "null")
except ValueError:
    health = None
print(json.dumps({"status": state.get("STATUS", "unknown"), "public_url": sys.argv[2], "mcp_url": sys.argv[2] + "/mcp",
                  "auth_provider": sys.argv[8], "iht_issuer": sys.argv[9] if sys.argv[8] == "iht" else None,
                  "gateway": bool(sys.argv[10]), "gateway_issuer": sys.argv[10] or None,
                  "gateway_audience": sys.argv[11] or None, "gateway_scope": sys.argv[12] or None,
                  "https": sys.argv[3], "image": sys.argv[4], "checkout_commit": sys.argv[5],
                  "installed_commit": state.get("INSTALLED_COMMIT"), "completed_at": state.get("COMPLETED_AT"),
                  "containers": [c for c in sys.argv[6].split(";") if c], "health": health, "certificate_not_after": sys.argv[7] or None,
                  "stages": {k[6:]: v for k, v in state.items() if k.startswith("STAGE_")}}, indent=2))
PY
    return 0
  fi
  step "InHouseOS server: $(state_get STATUS)"
  log "URL               : $PUBLIC_URL/mcp"
  log "auth provider     : $AUTH_PROVIDER"
  [ "$AUTH_PROVIDER" != iht ] || log "iht issuer        : $IHT_ISSUER (connect through iht; no instance login)"
  if [ -n "$GATEWAY_ISSUER" ]; then
    log "MCP gateway       : $GATEWAY_ISSUER; audience $GATEWAY_AUDIENCE; scope $GATEWAY_SCOPE"
  else
    log "MCP gateway       : off"
  fi
  [ "$HTTPS_MODE" != local ] || log "local mode        : loopback only; claude.ai cannot reach this directly; behind iht or a test VM"
  log "commit            : running ${img#"$IMAGE_REPO:"}, checkout $(commit_sha | cut -c1-12)"
  log "containers        : ${running:-none running}"
  log "health            : ${health:-no answer on 127.0.0.1:$LOCAL_PORT}"
  [ -z "$cert" ] || log "certificate until : $cert"
  [ "$(state_get STATUS)" != failed ] || log "failed stage      : $(state_get FAILED_STAGE) (run ./install.sh again)"
}

# ------------------------------------------------------------------ copy-backups
# The snapshots belong to the server's uid 10001 (mode 0600), so the installing user cannot read them
# in place. This copies them to DIR, owned by that user, for the tool that takes them off the box.
cmd_copy_backups() {
  local dest="$1" owner
  load_saved || die "not installed here. Run ./install.sh"
  [ -n "$dest" ] || die "copy-backups needs a destination folder"
  case "$dest" in /*) ;; *) dest="$PWD/$dest" ;; esac
  mkdir -p "$dest"; chmod 700 "$dest"
  if docker_rootless; then owner="0:0"; else owner="$(id -u):$(id -g)"; fi
  local src="${BACKUP_DIR:-iho_iho-backups}"
  quiet docker run --rm --user 0 --entrypoint sh -v "$src:/src:ro" -v "$dest:/dst" "$IMAGE_REPO:$IMAGE_TAG" \
    -c "for f in /src/iho-backup-*.tar.gz; do [ -e \"\$f\" ] || exit 3; [ -e \"/dst/\${f##*/}\" ] || cp \"\$f\" /dst/; done; chown -R $owner /dst; chmod 600 /dst/*" \
    || die "no snapshots to copy yet (or the copy failed)"
  ok "snapshots copied to $dest: $(ls "$dest" | grep -c '^iho-backup-') files, owned by $(id -un), mode 0600"
}

# ------------------------------------------------------------------ main
load_saved() { reset_conf; [ -f "$CONF_FILE" ] || return 1; parse_conf "$CONF_FILE"; validate_conf >/dev/null 2>&1 || validate_conf; IMAGE_TAG="$(state_get IMAGE_TAG)"; return 0; }

finish_report() {
  _out ""
  ok "InHouseOS is on the air: $PUBLIC_URL"
  if [ "$AUTH_PROVIDER" = iht ]; then
    log "Connect claude.ai through the iht ($IHT_ISSUER); this instance has no login of its own."
  elif [ "$HTTPS_MODE" != local ] || local_reachable; then
    log "In claude.ai: Customize > Connectors > Add custom connector > URL $PUBLIC_URL/mcp , then Connect"
    log "and sign in with $AUTH_PROVIDER as one of: ${ALLOWED_DOMAINS:+@${ALLOWED_DOMAINS//,/, @}}${ALLOWED_EMAILS:+ ${ALLOWED_EMAILS}}."
  fi
  [ "$HTTPS_MODE" != local ] || local_reachable || log "Local mode: claude.ai cannot reach $PUBLIC_URL; put an HTTPS proxy in front and set PUBLIC_URL to it."
  log "Admins: $ADMIN_EMAILS. Snapshots: ${BACKUP_DIR:-Docker volume iho_iho-backups}; ./install.sh copy-backups DIR hands you copies to take off this machine."
  log "Status: ./install.sh status   Update: ./install.sh --apply   Settings: change the answers and run ./install.sh again (server/.env holds the secrets, 0600)"
  [ "$HTTPS_MODE" != caddy ] || [ "$CADDY_TLS" != internal ] || warn "CADDY_TLS=internal: a test certificate; claude.ai will not connect until CADDY_TLS=acme"
  log "Took $(( $(now) - T_START )) s (${TIMINGS%, })."
}

main() {
  if [ "${1:-}" = doctor ]; then
    shift
    local doctor_args=()
    while [ $# -gt 0 ]; do
      case "$1" in
        --json|--verbose|--lint|--fix|--yes) doctor_args+=("$1") ;;
        *) fail "unknown doctor argument (see docs/doctor.md)"; exit 2 ;;
      esac
      shift
    done
    exec python3 "$IHO_ROOT/scripts/doctor.py" --root "$IHO_ROOT" --state-dir "$STATE_DIR" \
      --server-env "$SERVER_ENV" --answers "$CONF_FILE" "${doctor_args[@]}"
  fi
  ORIG_ARGS=("$@")
  MODE="install"; NON_INTERACTIVE=false; CONFIG_ARG=""; ASSUME_YES=false; RECONFIGURE=false; PULL=true
  SUB=""; JSON=false; GUIDE_WHAT=""; GUIDE_HOST=""; COPY_DEST=""; PRUNE_ALL=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --plan) MODE=plan ;;
      --apply) MODE=apply ;;
      --non-interactive) NON_INTERACTIVE=true ;;
      --config) [ $# -ge 2 ] || die "--config needs a file"; CONFIG_ARG="$2"; shift ;;
      --config=*) CONFIG_ARG="${1#*=}" ;;
      --yes|-y) ASSUME_YES=true ;;
      --reconfigure) RECONFIGURE=true ;;
      --no-pull) PULL=false ;;
      --json) JSON=true ;;
      --host) [ $# -ge 2 ] || die "--host needs a name"; GUIDE_HOST="$2"; shift ;;
      status|smoke|prune) SUB="$1" ;;
      --all) PRUNE_ALL=all ;;
      copy-backups) SUB=copy; [ $# -ge 2 ] && { COPY_DEST="$2"; shift; } ;;
      guide) SUB=guide; [ $# -ge 2 ] && { GUIDE_WHAT="$2"; shift; } ;;
      -h|--help) awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "${BASH_SOURCE[0]}"; exit 0 ;;
      *) die "unknown argument: $1 (see --help)" ;;
    esac
    shift
  done
  case "$SUB" in
    guide) [ -n "$GUIDE_HOST" ] || { [ -f "$CONF_FILE" ] && GUIDE_HOST="$(env_get "$CONF_FILE" IHO_HOSTNAME)"; }
           print_guide "$(lower "$GUIDE_WHAT")" "${GUIDE_HOST:-<your host>}"; exit 0 ;;
    status) cmd_status "$JSON"; exit 0 ;;
    copy) cmd_copy_backups "$COPY_DEST"; exit 0 ;;
    smoke) load_saved || die "not installed here. Run ./install.sh"; COMMIT="$(commit_sha)"
           [ "$(state_get INSTALLED_COMMIT)" = "$COMMIT" ] || COMMIT="$(state_get INSTALLED_COMMIT)"
           run_smoke; exit $? ;;
    prune) have docker && docker info >/dev/null 2>&1 || die "Docker is not reachable for this user"
           IMAGE_TAG="$(state_get IMAGE_TAG)"; prune_disk "$PRUNE_ALL"; exit 0 ;;
  esac
  [ -z "$PRUNE_ALL" ] || die "--all goes with prune (see --help)"
  [ "$NON_INTERACTIVE" = false ] || [ -n "$CONFIG_ARG" ] || [ -f "$CONF_FILE" ] || die "--non-interactive needs --config FILE"
  [ "$MODE" != apply ] || ASSUME_YES=true
  T_START="$(now)"; TIMINGS=""

  # answers: --config, else the saved ones, else the questions
  reset_conf
  if [ -n "$CONFIG_ARG" ]; then parse_conf "$CONFIG_ARG"
  elif [ -f "$CONF_FILE" ] && [ "$RECONFIGURE" = false ]; then parse_conf "$CONF_FILE"; log "using the saved answers in .iho/install.conf (--reconfigure to answer again)"
  elif [ "$NON_INTERACTIVE" = true ]; then die "--non-interactive needs --config FILE"
  else [ -f "$CONF_FILE" ] && parse_conf "$CONF_FILE"; interactive_conf; fi
  validate_conf || exit 1
  resolve_secrets || exit 1

  COMMIT="$(commit_sha)"
  if [ "$MODE" = apply ] && [ "$PULL" = true ] && git -C "$IHO_ROOT" rev-parse '@{u}' >/dev/null 2>&1; then
    step "Updating the checkout (git pull --ff-only)"
    git -C "$IHO_ROOT" pull --ff-only >&2 || die "git pull failed; resolve it, or run --apply --no-pull to install the checkout as it is"
    # the pull may have brought a new install.sh: run that one, without pulling again
    [ "$(commit_sha)" = "$COMMIT" ] || exec bash "$IHO_ROOT/install.sh" "${ORIG_ARGS[@]}" --no-pull
    COMMIT="$(commit_sha)"
  fi
  IMAGE_TAG="$(printf '%s' "$COMMIT" | cut -c1-12)"; [ "${COMMIT%-dirty}" = "$COMMIT" ] || IMAGE_TAG="${IMAGE_TAG}-dirty"
  [ "$COMMIT" != unknown ] || IMAGE_TAG="local"

  # an installed box at another commit is only changed by --apply
  local installed; installed="$(state_get INSTALLED_COMMIT)"
  if [ "$MODE" = install ] && [ -n "$installed" ] && [ "$installed" != "$COMMIT" ] && container_running iho; then
    die "the server runs commit ${installed:0:12} and this checkout is ${COMMIT:0:12}. To update (data kept, snapshot first): ./install.sh --apply"
  fi

  print_plan
  if [ "$MODE" = plan ]; then
    step "Preflight (read only)"; preflight || warn "fix the preflight problems above before installing"
    exit 0
  fi
  # a re-run on a box installed at this commit only verifies: nothing to confirm
  if [ "$(state_get STATUS)" = completed ] && [ "$installed" = "$COMMIT" ]; then ASSUME_YES=true; fi
  if [ "$ASSUME_YES" = false ] && [ "$NON_INTERACTIVE" = false ]; then
    printf 'Apply this plan now? [Y/n]: ' >&2; local yn; IFS= read -r yn || yn=n
    case "$yn" in ''|y|Y|yes) ;; *) die "nothing changed" ;; esac
  fi

  mkdir -p "$STATE_DIR"; chmod 700 "$STATE_DIR"
  if [ "$MODE" = apply ] && [ -n "$installed" ] && [ "$installed" != "$COMMIT" ]; then
    local snapshot snapshot_file snapshot_image
    step "Snapshot before the update"
    if container_running iho; then
      snapshot="$(docker exec iho iho backup-now)" || die "snapshot before the update failed; nothing updated"
    else
      snapshot_image="$(docker inspect -f '{{.Config.Image}}' iho)" || die "cannot find the old server for a snapshot; nothing updated"
      local plain_env rc=0
      plain_env="$(plain_env_file "$SERVER_ENV")" || die "cannot prepare the server settings for a snapshot; nothing updated"
      snapshot="$(docker run --rm --volumes-from iho --env-file "$plain_env" "$snapshot_image" iho backup-now)" || rc=$?
      rm -f "$plain_env"
      [ "$rc" = 0 ] || die "snapshot before the update failed; nothing updated"
    fi
    [ "$(printf '%s' "$snapshot" | json_field '["ok"]')" = True ] || die "snapshot before the update failed; nothing updated"
    snapshot_file="$(printf '%s' "$snapshot" | json_field '["file"]')"
    ok "snapshot taken: ${BACKUP_DIR:-/backups}/$snapshot_file"
  fi
  trap on_exit EXIT
  write_conf "$CONF_FILE"
  state_set STATUS running; state_set FAILED_STAGE ""; state_set STARTED_AT "$(date -u +%Y-%m-%dT%H:%M:%SZ)"

  stage preflight "Preflight"; preflight || exit 1; stage_done

  stage env "Settings"
  write_server_env
  write_compose_env
  state_set IMAGE_TAG "$IMAGE_TAG"
  [ "$ENV_CHANGED" = false ] || [ "${SECRET_SOURCE#file }" = "$SECRET_SOURCE" ] || log "the client secret now lives in server/.env; you may delete ${SECRET_SOURCE#file }"
  stage_done

  stage image "Image"
  build_image
  prepare_backup_dir
  stage_done

  stage server "Server"; start_server; stage_done
  stage https "HTTPS ($HTTPS_MODE)"; start_https; stage_done
  stage smoke "Smoke tests"; run_smoke; stage_done

  state_set STATUS completed; state_set INSTALLED_COMMIT "$COMMIT"; state_set COMPLETED_AT "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  state_set SECONDS_total "$(( $(now) - T_START ))"
  # keep the image in use and the one before it (a rollback); older iho-server tags and the build
  # cache this build left behind go, so updates do not fill a small disk
  [ "$(state_get LAST_IMAGE_TAG)" = "$IMAGE_TAG" ] || { state_set PREVIOUS_IMAGE_TAG "$(state_get LAST_IMAGE_TAG)"; state_set LAST_IMAGE_TAG "$IMAGE_TAG"; }
  prune_disk
  finish_report
}

# sourced by scripts/tests/install-test.sh for the pure parts
if [ "${IHO_INSTALL_SOURCE_ONLY:-}" != 1 ]; then main "$@"; fi
