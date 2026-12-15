#!/usr/bin/env bash
# Tests for the pure parts of install.sh: config parsing, validation, secrets, .env writing,
# idempotency, the plan. No Docker, no network: docker and curl are stubs that fail.
#
#   bash scripts/tests/install-test.sh
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/iho-install-test.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/bin" "$WORK/home"
for c in docker curl getent; do printf '#!/bin/sh\nexit 1\n' > "$WORK/bin/$c"; chmod +x "$WORK/bin/$c"; done
export PATH="$WORK/bin:$PATH" HOME="$WORK/home"

PASS=0; FAILS=0
pass() { PASS=$((PASS + 1)); printf 'ok   %s\n' "$1"; }
flunk() { FAILS=$((FAILS + 1)); printf 'FAIL %s\n' "$1"; [ -z "${2:-}" ] || printf '     %s\n' "$2"; }
expect() { # expect "name" command...
  local name="$1"; shift
  if "$@"; then pass "$name"; else flunk "$name"; fi
}
contains() { case "$1" in *"$2"*) return 0 ;; *) return 1 ;; esac; }
lacks() { ! contains "$1" "$2"; }
not() { ! "$@"; }

SECRET="GOCSPX-s3cr3t-Value_42~xyz.Q"
TUNNEL_TOK="$(printf '{"a":"acct0123","t":"6ff42ae2-765d-4adf-8112-31c55c1551ef","s":"c2VjcmV0LXNlY3JldC1zZWNyZXQ="}' | base64 | tr -d '\n')"
printf '%s\n' "$SECRET" > "$WORK/secret"

# Only official, clean releases link to the upstream source.
sha=0123456789abcdef0123456789abcdef01234567
official=https://github.com/InHouse-Technology/inhouseos
source_check() {
  ( IHO_INSTALL_SOURCE_ONLY=1; . "$ROOT/install.sh"
    COMMIT="$1"; remote_url="$2"; available="$3"; extra="$4"
    git() {
      case "$3" in
        remote) echo "$remote_url" ;;
        merge-base) return "$available" ;;
        ls-files) echo "$extra" ;;
        *) return 1 ;;
      esac
    }
    release_source_url )
}
expect "source: official commit" test "$(source_check "$sha" "$official.git" 0 "")" = "$official/tree/$sha"
expect "source: local edits" test -z "$(source_check "$sha-dirty" "$official" 0 "")"
expect "source: private origin" test -z "$(source_check "$sha" https://example.org/repo 0 "")"
expect "source: local commit" test -z "$(source_check "$sha" "$official" 1 "")"
expect "source: new files" test -z "$(source_check "$sha" "$official" 0 new.py)"

# a run of install.sh's functions in a subshell, with its own state dir and server env
fresh() { # fresh NAME: per-test dirs, exported for the subshell
  T="$WORK/$1"; mkdir -p "$T"
  export IHO_STATE_DIR="$T/state" IHO_SERVER_ENV="$T/server.env"
}
lib() { # lib 'commands': runs them with install.sh sourced; stdout+stderr
  ( IHO_INSTALL_SOURCE_ONLY=1; set -euo pipefail; . "$ROOT/install.sh"
    RECONFIGURE=false; NON_INTERACTIVE=true; MODE=install; reset_conf; eval "$1" ) 2>&1
}
conf() { # conf FILE lines...: a config file
  local f="$1"; shift; printf '%s\n' "$@" > "$f"
}
BASE_CONF=(
  "# a comment"
  "IHO_HOSTNAME=OS.Example.com"
  "HTTPS_MODE=caddy"
  "AUTH_PROVIDER=google"
  "OIDC_CLIENT_ID=123-abc.apps.googleusercontent.com"
  "OIDC_CLIENT_SECRET_FILE=$WORK/secret"
  "ADMIN_EMAILS=Ana@Example.com, bia@example.com"
  "COMPANY_NAME=\"Example Ltda\""
  "BACKUP_DIR="
)

# ---------------------------------------------------------------- parsing and validation
fresh parse
conf "$T/a.conf" "${BASE_CONF[@]}"
out="$(lib "parse_conf '$T/a.conf'; validate_conf; echo \"H=\$IHO_HOSTNAME U=\$PUBLIC_URL R=\$REDIRECT_URI D=\$ALLOWED_DOMAINS A=\$ADMIN_EMAILS C=\$COMPANY_NAME P=\$OIDC_PROVIDER I=\$OIDC_ISSUER\"")"
expect "parse: lowercases the host, derives URL and redirect" contains "$out" "H=os.example.com U=https://os.example.com R=https://os.example.com/oauth/callback"
expect "parse: allowed domain defaults to the admin's domain" contains "$out" "D=example.com A=ana@example.com,bia@example.com"
expect "parse: quotes removed, spaces kept" contains "$out" "C=Example Ltda"
expect "parse: google issuer" contains "$out" "P=google I=https://accounts.google.com"

conf "$T/b.conf" "${BASE_CONF[@]}" "HOSTNAME_TYPO=x"
out="$(lib "parse_conf '$T/b.conf'")"; rc=$?
expect "parse: unknown key stops" [ "$rc" -ne 0 ]
expect "parse: unknown key is named" contains "$out" "unknown key HOSTNAME_TYPO"

conf "$T/legacy.conf" "${BASE_CONF[@]}" "ENTRA_TENANT="
out="$(lib "parse_conf '$T/legacy.conf'; validate_conf; echo OK")"; rc=$?
expect "parse: answers saved before Microsoft was removed still load (ENTRA_TENANT ignored)" [ "$rc" -eq 0 ]
expect "parse: the legacy key does not stop the update" contains "$out" "OK"

conf "$T/c.conf" "${BASE_CONF[@]}" "OIDC_CLIENT_SECRET=$SECRET"
out="$(lib "parse_conf '$T/c.conf'")"; rc=$?
expect "parse: a secret in the config is refused" [ "$rc" -ne 0 ]
expect "parse: the refusal does not echo the secret" lacks "$out" "$SECRET"
expect "parse: the refusal says to use a file" contains "$out" "OIDC_CLIENT_SECRET_FILE"

conf "$T/d.conf" "${BASE_CONF[@]}" "COMPANY_NAME=\$(touch $T/pwned)"
lib "parse_conf '$T/d.conf'" >/dev/null
expect "parse: a value is never executed" [ ! -e "$T/pwned" ]

conf "$T/e.conf" "IHO_HOSTNAME=https://bad_host:443" "AUTH_PROVIDER=okta" "ADMIN_EMAILS=not-an-email" "HTTPS_MODE=ngrok"
out="$(lib "parse_conf '$T/e.conf'; validate_conf")"; rc=$?
expect "validate: bad answers stop" [ "$rc" -ne 0 ]
expect "validate: every problem listed at once" bash -c 'for w in IHO_HOSTNAME HTTPS_MODE AUTH_PROVIDER OIDC_CLIENT_ID not-an-email; do case "$1" in *"$w"*) ;; *) exit 1 ;; esac; done' _ "$out"

conf "$T/f.conf" "${BASE_CONF[@]}" "IHO_HOSTNAME=localhost.localhost"
out="$(lib "parse_conf '$T/f.conf'; validate_conf")"; rc=$?
expect "validate: localhost is refused (claude.ai needs a public URL)" [ "$rc" -ne 0 ]

# Old saved configs must stop before obsolete keys, other validation, prompts or preflight.
removed_message() { printf 'AUTH_PROVIDER=%s was removed; for Microsoft Entra ID use AUTH_PROVIDER=oidc with OIDC_ISSUER=https://login.microsoftonline.com/<tenant-id>/v2.0 (docs/self-host.md).' "$1"; }
for provider in entra microsoft ENTRA; do
  for order in before after; do
    if [ "$order" = before ]; then
      conf "$T/g.conf" "ENTRA_TENANT=old-tenant" " AUTH_PROVIDER = '$provider' "
    else
      conf "$T/g.conf" "AUTH_PROVIDER=$provider" "ENTRA_TENANT=old-tenant"
    fi
    out="$(cd "$ROOT" && bash ./install.sh --plan --non-interactive --config "$T/g.conf" 2>&1)"; rc=$?
    expect "removed provider ($provider, tenant $order): stops" [ "$rc" -ne 0 ]
    expect "removed provider ($provider, tenant $order): one-line migration message" [ "$out" = "$(removed_message "$(printf %s "$provider" | tr A-Z a-z)")" ]
  done
done
mkdir -p "$IHO_STATE_DIR"
cp "$T/g.conf" "$IHO_STATE_DIR/install.conf"
for mode in --non-interactive --reconfigure --apply; do
  out="$(cd "$ROOT" && bash ./install.sh "$mode" 2>&1)"; rc=$?
  expect "removed saved provider ($mode): stops" [ "$rc" -ne 0 ]
  expect "removed saved provider ($mode): one-line migration message" [ "$out" = "$(removed_message entra)" ]
done
expect "removed saved provider: no server settings written" [ ! -e "$IHO_SERVER_ENV" ]
out="$(lib 'AUTH_PROVIDER=entra; validate_conf')"; rc=$?
expect "removed provider: direct validation stops" [ "$rc" -ne 0 ]
expect "removed provider: direct validation gives migration message" [ "$out" = "$(removed_message entra)" ]

conf "$T/i.conf" "${BASE_CONF[@]}" "ALLOWED_DOMAINS=other.com"
out="$(lib "parse_conf '$T/i.conf'; validate_conf")"; rc=$?
expect "validate: an admin who could not sign in is refused" [ "$rc" -ne 0 ]
expect "validate: and the message says what to add" contains "$out" "add example.com to ALLOWED_DOMAINS"

conf "$T/j.conf" "${BASE_CONF[@]}" "OIDC_CLIENT_ID=not-a-google-id"
out="$(lib "parse_conf '$T/j.conf'; validate_conf")"
expect "validate: a client id that does not look like Google's warns" contains "$out" "apps.googleusercontent.com"

# ---------------------------------------------------------------- secrets
fresh secrets
conf "$T/a.conf" "${BASE_CONF[@]}"
out="$(lib "parse_conf '$T/a.conf'; validate_conf; resolve_secrets; [ \"\$OIDC_SECRET\" = '$SECRET' ] && echo SAME; echo \"S=\$SECRET_SOURCE\"")"
expect "secret: read from the file, trailing newline dropped" contains "$out" "SAME"
expect "secret: the source is the file" contains "$out" "S=file $WORK/secret"
printf "bad'quote-secret\n" > "$T/badsecret"
conf "$T/b.conf" "${BASE_CONF[@]}" "OIDC_CLIENT_SECRET_FILE=$T/badsecret"
out="$(lib "parse_conf '$T/b.conf'; validate_conf; resolve_secrets")"; rc=$?
expect "secret: a quote in the secret is refused" [ "$rc" -ne 0 ]
expect "secret: the refusal does not echo it" lacks "$out" "bad'quote"
conf "$T/c.conf" "${BASE_CONF[@]}" "OIDC_CLIENT_SECRET_FILE=$T/missing"
out="$(lib "parse_conf '$T/c.conf'; validate_conf; resolve_secrets")"; rc=$?
expect "secret: non-interactive without a secret stops" [ "$rc" -ne 0 ]
expect "secret: and says who writes the file" contains "$out" "the person writes it"
# the client file Google downloads (one JSON line) works as the secret file, for the same client only
printf '{"web":{"client_id":"123-abc.apps.googleusercontent.com","project_id":"p","client_secret":"%s","redirect_uris":["https://os.example.com/oauth/callback"]}}\n' "$SECRET" > "$T/google.json"
conf "$T/j.conf" "${BASE_CONF[@]}" "OIDC_CLIENT_SECRET_FILE=$T/google.json"
out="$(lib "parse_conf '$T/j.conf'; validate_conf; resolve_secrets; [ \"\$OIDC_SECRET\" = '$SECRET' ] && echo SAME")"
expect "secret: Google's client JSON gives its client_secret" contains "$out" "SAME"
expect "secret: and never prints it" lacks "$out" "$SECRET"
conf "$T/k.conf" "${BASE_CONF[@]}" "OIDC_CLIENT_ID=999-other.apps.googleusercontent.com" "OIDC_CLIENT_SECRET_FILE=$T/google.json"
out="$(lib "parse_conf '$T/k.conf'; validate_conf; resolve_secrets")"; rc=$?
expect "secret: a client JSON for another client is refused" [ "$rc" -ne 0 ]
expect "secret: the refusal names both clients" contains "$out" "is for client 123-abc.apps.googleusercontent.com, but OIDC_CLIENT_ID is 999-other"
expect "secret: and not the secret" lacks "$out" "$SECRET"
printf '{"web":{"client_id":"123-abc.apps.googleusercontent.com"}}\n' > "$T/nosecret.json"
conf "$T/l.conf" "${BASE_CONF[@]}" "OIDC_CLIENT_SECRET_FILE=$T/nosecret.json"
out="$(lib "parse_conf '$T/l.conf'; validate_conf; resolve_secrets")"; rc=$?
expect "secret: a JSON without client_secret is refused" [ "$rc" -ne 0 ]
expect "secret: and says which file is expected" contains "$out" "Google Cloud > Credentials"
out="$(lib "check_tunnel_token '$TUNNEL_TOK' && echo GOOD")"
expect "tunnel: a well-formed token passes" contains "$out" "GOOD"
out="$(lib "check_tunnel_token 'eyJhIjoibm9wZSJ9-garbage-token-value'")"; rc=$?
expect "tunnel: a malformed token is refused" [ "$rc" -ne 0 ]
expect "tunnel: the refusal does not echo it" lacks "$out" "garbage-token-value"

out="$(printf 'typed-secret-value-123\n' | lib "NON_INTERACTIVE=false; get_secret 'client secret' '' '' 'server/.env' V S 'missing'; [ \"\$V\" = typed-secret-value-123 ] && echo \"GOT \$S\"")"
expect "prompt: a typed secret is taken, and not echoed" contains "$out" "GOT typed"
expect "prompt: the typed value is not printed" lacks "$out" "typed-secret-value-123"
out="$(printf '\n' | lib "NON_INTERACTIVE=false; RECONFIGURE=true; get_secret 'client secret' '' 'stored-secret-xyz' 'server/.env' V S 'missing'; [ \"\$V\" = stored-secret-xyz ] && echo \"GOT \$S\"")"
expect "prompt: Enter keeps the stored secret" contains "$out" "GOT kept from server/.env"
out="$(printf '@%s\n' "$WORK/secret" | lib "NON_INTERACTIVE=false; get_secret 'client secret' '' '' 'server/.env' V S 'missing'; [ \"\$V\" = '$SECRET' ] && echo \"GOT \$S\"")"
expect "prompt: @/path reads the secret from that file" contains "$out" "GOT file $WORK/secret"

# ---------------------------------------------------------------- .env writing
fresh envfile
printf "# my notes\nIHO_COMPANY_MEETING_NOTES='Gemini notes in Google Drive'\nIHO_PUBLIC_URL=http://old\n" > "$IHO_SERVER_ENV"
conf "$T/a.conf" "${BASE_CONF[@]}"
run_env='parse_conf "$1"; validate_conf; resolve_secrets; write_server_env'
out1="$(lib "set -- '$T/a.conf'; $run_env")"
expect ".env: written with mode 600" [ "$(ls -l "$IHO_SERVER_ENV" | cut -c1-10)" = "-rw-------" ]
expect ".env: the output never shows the secret" lacks "$out1" "$SECRET"
expect ".env: the output lists key names" contains "$out1" "IHO_OIDC_CLIENT_SECRET"
expect ".env: holds the secret, single-quoted" grep -qx "IHO_OIDC_CLIENT_SECRET='$SECRET'" "$IHO_SERVER_ENV"
expect ".env: standalone mode and public URL replaced in place" grep -qx "IHO_PUBLIC_URL='https://os.example.com'" "$IHO_SERVER_ENV"
expect ".env: no duplicate keys" [ -z "$(sed -n 's/=.*//p' "$IHO_SERVER_ENV" | sort | uniq -d)" ]
expect ".env: other keys and comments kept" grep -q "IHO_COMPANY_MEETING_NOTES='Gemini notes in Google Drive'" "$IHO_SERVER_ENV"
expect ".env: comment kept" grep -q "^# my notes" "$IHO_SERVER_ENV"
expect ".env: admins are tracker admins too" grep -qx "IHO_TRACKER_ADMIN_EMAILS='ana@example.com,bia@example.com'" "$IHO_SERVER_ENV"
expect ".env: backups on, in the container's /backups" grep -qx "IHO_BACKUP_DIR='/backups'" "$IHO_SERVER_ENV"
sum1="$(cksum < "$IHO_SERVER_ENV")"
out2="$(lib "set -- '$T/a.conf'; $run_env")"
expect ".env: a second run changes nothing (idempotent)" [ "$(cksum < "$IHO_SERVER_ENV")" = "$sum1" ]
expect ".env: and says so" contains "$out2" "server/.env unchanged"
rm -f "$WORK/secret.moved"; mv "$WORK/secret" "$WORK/secret.moved"
out3="$(lib "set -- '$T/a.conf'; $run_env")"; rc=$?
expect ".env: with the secret file deleted, the stored secret is kept" [ "$rc" -eq 0 ]
expect ".env: still unchanged" [ "$(cksum < "$IHO_SERVER_ENV")" = "$sum1" ]
mv "$WORK/secret.moved" "$WORK/secret"
out="$(lib "env_set '$IHO_SERVER_ENV' IHO_X \"it's\"")"; rc=$?
expect ".env: a value with a single quote is refused" [ "$rc" -ne 0 ]

# ---------------------------------------------------------------- caddy and config files
fresh files
conf "$T/a.conf" "${BASE_CONF[@]}" "ACME_EMAIL=ops@example.com"
out="$(lib "parse_conf '$T/a.conf'; validate_conf; render_caddyfile")"
expect "caddy: site block for the host to iho:8080" contains "$out" "os.example.com {"
expect "caddy: acme email set" contains "$out" "email ops@example.com"
expect "caddy: no tls internal in acme mode" lacks "$out" "tls internal"
out="$(lib "parse_conf '$T/a.conf'; CADDY_TLS=internal; validate_conf; render_caddyfile")"
expect "caddy: internal mode for tests" contains "$out" "tls internal"
r1="$(lib "parse_conf '$T/a.conf'; validate_conf; render_caddyfile | write_if_changed '$T/Caddyfile'")"
r2="$(lib "parse_conf '$T/a.conf'; validate_conf; render_caddyfile | write_if_changed '$T/Caddyfile'")"
expect "caddy: first write changes, second does not" [ "$r1" = changed -a "$r2" = unchanged ]
lib "mkdir -p '$IHO_STATE_DIR'; parse_conf '$T/a.conf'; validate_conf; write_conf '$T/saved.conf'" >/dev/null
out="$(lib "parse_conf '$T/saved.conf'; validate_conf; echo \"H=\$IHO_HOSTNAME\"")"
expect "saved answers parse back" contains "$out" "H=os.example.com"
expect "saved answers hold no secret" not grep -q "$SECRET" "$T/saved.conf"

# ---------------------------------------------------------------- the whole script, without Docker
fresh plan
conf "$T/a.conf" "${BASE_CONF[@]}"
out="$(cd "$ROOT" && bash ./install.sh --plan --config "$T/a.conf" 2>&1)"; rc=$?
expect "plan: exits 0 even when preflight fails" [ "$rc" -eq 0 ]
expect "plan: shows the redirect URI to register" contains "$out" "https://os.example.com/oauth/callback"
expect "plan: shows the MCP URL" contains "$out" "https://os.example.com/mcp"
expect "plan: never shows the secret" lacks "$out" "$SECRET"
expect "plan: preflight reports Docker missing" contains "$out" "Docker"
expect "plan: writes nothing" [ ! -e "$IHO_STATE_DIR" -a ! -e "$IHO_SERVER_ENV" ]
out="$(cd "$ROOT" && bash ./install.sh --non-interactive --config "$T/a.conf" 2>&1)"; rc=$?
expect "install without Docker stops in preflight" [ "$rc" -ne 0 ]
expect "and records the failed stage" grep -q "FAILED_STAGE='preflight'" "$IHO_STATE_DIR/state.env"
expect "and never prints the secret" lacks "$out" "$SECRET"
out="$(cd "$ROOT" && bash ./install.sh --non-interactive 2>&1)"; rc=$?
expect "re-run without --config uses the saved answers" contains "$out" "using the saved answers"
out="$(cd "$ROOT" && IHO_STATE_DIR="$T/none" bash ./install.sh --non-interactive 2>&1)"; rc=$?
expect "--non-interactive without any config stops" [ "$rc" -ne 0 ]
out="$(cd "$ROOT" && bash ./install.sh guide google --host os.example.com 2>&1)"
expect "guide google: the exact redirect URI and Internal audience" bash -c 'case "$1" in *"https://os.example.com/oauth/callback"*Internal*|*Internal*"https://os.example.com/oauth/callback"*) exit 0;; esac; exit 1' _ "$out"
for provider in entra microsoft; do
  out="$(cd "$ROOT" && bash ./install.sh guide "$provider" --host os.example.com 2>&1)"; rc=$?
  expect "removed guide ($provider): stops" [ "$rc" -ne 0 ]
  expect "removed guide ($provider): only Google guide offered" [ "$out" = "[xx] guide: google" ]
done
out="$(cd "$ROOT" && bash ./install.sh --bogus 2>&1)"; rc=$?
expect "unknown argument stops" [ "$rc" -ne 0 ]

# ---------------------------------------------------------------- hosted / local modes
fresh hosted
conf "$T/hosted.conf" "HTTPS_MODE=local" "AUTH_PROVIDER=iht" "ADMIN_EMAILS=ana@example.com" "LOCAL_PORT=8765"
out="$(lib "parse_conf '$T/hosted.conf'; validate_conf; resolve_secrets; echo \"U=\$PUBLIC_URL I=\$IHT_ISSUER R=\$REDIRECT_URI\"; write_server_env")"; rc=$?
expect "iht/local: no hostname or login credentials required" [ "$rc" -eq 0 ]
expect "iht/local: default issuer and loopback URL" contains "$out" "U=http://127.0.0.1:8765 I=https://inhouse.technology R="
expect "iht: env selects hosted auth" grep -qx "IHO_AUTH_MODE='iht'" "$IHO_SERVER_ENV"
expect "iht: env writes issuer" grep -qx "IHO_IHT_ISSUER='https://inhouse.technology'" "$IHO_SERVER_ENV"
expect "iht: people policy retained" grep -qx "IHO_ALLOWED_DOMAINS='example.com'" "$IHO_SERVER_ENV"
for url in https://company.example.com http://127.0.0.1:8765; do
  out="$(lib "parse_conf '$T/hosted.conf'; PUBLIC_URL='$url'; validate_conf; echo \"U=\$PUBLIC_URL\"")"; rc=$?
  expect "local: accepts origin $url" [ "$rc" -eq 0 ]
  expect "local: keeps override $url" contains "$out" "U=$url"
done
for url in ftp://example.com https://example.com/path https://example.com/ https://user:pass@example.com 'https://example.com?x=1' 'https://example.com#frag' http://example.com:99999; do
  out="$(lib "parse_conf '$T/hosted.conf'; PUBLIC_URL='$url'; validate_conf")"; rc=$?
  expect "local: refuses invalid PUBLIC_URL $url" [ "$rc" -ne 0 ]
done
for issuer in '' http://example.com https://example.com/; do
  out="$(lib "parse_conf '$T/hosted.conf'; IHT_ISSUER='$issuer'; validate_conf")"; rc=$?
  expect "iht: refuses invalid issuer '$issuer'" [ "$rc" -ne 0 ]
  expect "iht: error identifies issuer" contains "$out" IHT_ISSUER
done
for port in 0 65536 99999 invalid; do
  out="$(lib "parse_conf '$T/hosted.conf'; LOCAL_PORT='$port'; validate_conf")"; rc=$?
  expect "local: refuses invalid port $port" [ "$rc" -ne 0 ]
done
out="$(lib "parse_conf '$T/hosted.conf'; ALLOWED_DOMAINS=other.com; validate_conf")"; rc=$?
expect "iht: an admin outside the lists still signs in through iht membership" [ "$rc" -eq 0 ]
out="$(lib "parse_conf '$T/hosted.conf'; ALLOWED_DOMAINS=other.com; GATEWAY_ISSUER=https://gateway.example.com; GATEWAY_AUDIENCE=iho; GATEWAY_SCOPE=iho.tools; validate_conf")"; rc=$?
expect "iht + gateway door: admin must pass people policy" [ "$rc" -ne 0 ]
expect "iht + gateway door: the message says what to add" contains "$out" "add example.com to ALLOWED_DOMAINS"
out="$(cd "$ROOT" && bash ./install.sh --plan --non-interactive --config "$T/hosted.conf" 2>&1)"; rc=$?
expect "iht/local: whole plan without credentials exits 0" [ "$rc" -eq 0 ]
expect "local: plan explains reachability" contains "$out" "claude.ai cannot reach"
expect "local: plan says what makes it reachable" contains "$out" "put an HTTPS proxy in front and set PUBLIC_URL"
expect "iht: plan skips redirect URI" lacks "$out" "redirect URI"
conf "$T/proxy.conf" "${BASE_CONF[@]}" "HTTPS_MODE=local" "PUBLIC_URL=https://os.example.com"
out="$(lib "parse_conf '$T/proxy.conf'; validate_conf; resolve_secrets; COMMIT=test; IMAGE_TAG=test; print_plan")"
expect "local behind a proxy: plan names the proxy" contains "$out" "behind your HTTPS proxy at https://os.example.com"
expect "iht: plan skips login guide" lacks "$out" "guide"
expect "iht: preflight skips OIDC discovery" lacks "$out" "openid-configuration"
expect "local: preflight skips DNS" lacks "$out" "does not resolve"
# a real discovery document spans many lines (Google's does); both endpoints must be found anyway
conf "$T/disco.conf" "${BASE_CONF[@]}"
DISCO_MULTI='{\n "issuer": "https://accounts.google.com",\n "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",\n "token_endpoint": "https://oauth2.googleapis.com/token",\n "userinfo_endpoint": "https://openidconnect.googleapis.com/v1/userinfo"\n}'
out="$(lib "parse_conf '$T/disco.conf'; validate_conf; curl() { printf '%b' '$DISCO_MULTI'; }; getent() { return 1; }; port_busy() { return 1; }; preflight" 2>&1)"
expect "preflight: a multi-line discovery document passes" contains "$out" "sign-in provider answers: https://accounts.google.com"
expect "preflight: a multi-line discovery document is not refused" lacks "$out" "no token_endpoint"
DISCO_NOUSER='{\n "authorization_endpoint": "x",\n "token_endpoint": "y"\n}'
out="$(lib "parse_conf '$T/disco.conf'; validate_conf; curl() { printf '%b' '$DISCO_NOUSER'; }; getent() { return 1; }; port_busy() { return 1; }; preflight" 2>&1)"
expect "preflight: a discovery document without userinfo is refused" contains "$out" "no token_endpoint or userinfo_endpoint"
# Auth and transport are independent: hosted can use either HTTPS front; local can use standalone.
for transport in caddy tunnel; do
  out="$(lib "parse_conf '$T/hosted.conf'; HTTPS_MODE='$transport'; IHO_HOSTNAME=os.example.com; validate_conf; echo \"U=\$PUBLIC_URL\"")"; rc=$?
  expect "iht: accepts $transport without OIDC credentials" [ "$rc" -eq 0 ]
  expect "iht: $transport derives public HTTPS URL" contains "$out" "U=https://os.example.com"
done
out="$(lib "parse_conf '$T/hosted.conf'; AUTH_PROVIDER=google; OIDC_CLIENT_ID=123.apps.googleusercontent.com; validate_conf; echo \"R=\$REDIRECT_URI\"")"; rc=$?
expect "local: also accepts standalone auth" [ "$rc" -eq 0 ]
expect "local: standalone callback uses local URL" contains "$out" "R=http://127.0.0.1:8765/oauth/callback"
# Fake only the transport; smoke must choose hosted checks and reject the wrong health mode.
out="$(lib 'AUTH_PROVIDER=iht; HTTPS_MODE=local; PUBLIC_URL=http://127.0.0.1:8765; COMMIT=test;
  s_local_health() { return 0; }; s_public_health() { return 0; }; s_backup() { return 0; };
  s_pr_metadata() { return 0; }; s_mcp_401() { return 0; };
  https_curl() { echo "{\"auth_mode\":\"iht\",\"iht\":true}"; };
  s_as_metadata() { echo WRONG; return 1; }; s_signin_path() { echo WRONG; return 1; };
  run_smoke')"; rc=$?
expect "iht: smoke passes hosted health without OAuth calls" [ "$rc" -eq 0 ]
expect "iht: smoke never calls local sign-in checks" lacks "$out" WRONG
out="$(lib 'https_curl() { echo "{\"auth_mode\":\"standalone\",\"iht\":true}"; }; s_iht_health')"; rc=$?
expect "iht: smoke refuses standalone health" [ "$rc" -ne 0 ]

# Local startup removes old fronts and activates only the server; no Docker is used here.
out="$(lib 'HTTPS_MODE=local; LOCAL_PORT=8765;
  quiet() { "$@"; }; docker() { echo "docker $*" >> "$T/docker.calls"; }; dc() { echo "compose $*" >&2; };
  start_https')"; rc=$?
expect "local: startup succeeds without proxy health or token" [ "$rc" -eq 0 ]
expect "local: startup selects only the server" contains "$out" "compose up -d iho"
expect "local: startup removes both old fronts" grep -qx "docker rm -f iho-caddy iho-cloudflared" "$T/docker.calls"
expect "local: startup skips tunnel connection wait" lacks "$out" "tunnel connected"
# Tunnel startup reads cloudflared's logs whole. With `docker logs | grep -q`, pipefail turned
# grep's early exit into SIGPIPE for docker logs, and a connected tunnel failed the stage.
tunnel_lib() { # tunnel_lib 'what docker logs prints': start_https in tunnel mode, fake clock
  rm -f "$T/clock"
  lib "HTTPS_MODE=tunnel; TUNNEL_TOKEN=; IHO_HOSTNAME=iho.example.com; PUBLIC_URL=https://iho.example.com;
  quiet() { \"\$@\"; }; dc() { :; }; sleep() { :; }; https_curl() { return 0; };
  now() { local c; c=\$(cat '$T/clock' 2>/dev/null || echo 0); echo \$((c + 5)) > '$T/clock'; echo \$c; };
  docker() { case \"\$1\" in logs) $1 ;; esac; };
  start_https"
}
out="$(tunnel_lib 'printf "INF Registered tunnel connection connIndex=0\n"; command sleep 0.1; seq 1 20000')"; rc=$?
expect "tunnel: a connected tunnel passes even when the logs are long" [ "$rc" -eq 0 ]
expect "tunnel: says the tunnel connected" contains "$out" "tunnel connected to Cloudflare"
out="$(tunnel_lib 'printf "ERR Unauthorized: invalid token\n"')"; rc=$?
expect "tunnel: a refused token still fails" [ "$rc" -ne 0 ]
expect "tunnel: names the refused token" contains "$out" "Cloudflare refused the tunnel token"
out="$(tunnel_lib 'printf "INF Starting tunnel\n"')"; rc=$?
expect "tunnel: no connection fails at the deadline" [ "$rc" -ne 0 ]
expect "tunnel: says it did not connect" contains "$out" "the tunnel did not connect"
# Status remains useful without a running daemon and identifies hosted mode.
lib "parse_conf '$T/hosted.conf'; validate_conf; mkdir -p '$IHO_STATE_DIR'; write_conf '$IHO_STATE_DIR/install.conf'" >/dev/null
out="$(cd "$ROOT" && bash ./install.sh status --json 2>/dev/null)"; rc=$?
expect "iht/local: JSON status works without a running instance" [ "$rc" -eq 0 ]
expect "iht/local: JSON status identifies auth provider" contains "$out" '"auth_provider": "iht"'
expect "iht/local: JSON status identifies transport" contains "$out" '"https": "local"'
out="$(cd "$ROOT" && bash ./install.sh status 2>&1)"
expect "local: human status explains reachability" contains "$out" "claude.ai cannot reach this directly"

# ---------------------------------------------------------------- gateway provider door (LAB-151)
fresh gateway
conf "$T/a.conf" "${BASE_CONF[@]}" "GATEWAY_ISSUER=https://internal-mcp.example.com/" \
  "GATEWAY_AUDIENCE=inhouseos.internal-mcp" "GATEWAY_SCOPE=inhouseos.tools"
out="$(lib "parse_conf '$T/a.conf'; validate_conf; resolve_secrets; write_server_env; write_conf '$T/saved.conf'; COMMIT=test; IMAGE_TAG=test; print_plan")"; rc=$?
expect "gateway: configured answers validate and write" [ "$rc" -eq 0 ]
expect "gateway: normalized issuer in env" grep -qx "IHO_GATEWAY_ISSUER='https://internal-mcp.example.com'" "$IHO_SERVER_ENV"
expect "gateway: audience in env" grep -qx "IHO_GATEWAY_AUDIENCE='inhouseos.internal-mcp'" "$IHO_SERVER_ENV"
expect "gateway: scope in env" grep -qx "IHO_GATEWAY_SCOPE='inhouseos.tools'" "$IHO_SERVER_ENV"
expect "gateway: plan shows issuer, audience and scope" contains "$out" "MCP gateway       : https://internal-mcp.example.com; audience inhouseos.internal-mcp; scope inhouseos.tools"
expect "gateway: plan explains SSO bypass" contains "$out" "/api/internal/mcp/v1 (must bypass any SSO proxy"
out="$(lib "parse_conf '$T/saved.conf'; validate_conf; echo G=\$GATEWAY_ISSUER,A=\$GATEWAY_AUDIENCE,S=\$GATEWAY_SCOPE")"
expect "gateway: saved answers round trip" contains "$out" "G=https://internal-mcp.example.com,A=inhouseos.internal-mcp,S=inhouseos.tools"
out="$(lib "parse_conf '$T/a.conf'; GATEWAY_JWKS_URL=http://mcp:8090/.well-known/jwks.json; validate_conf; resolve_secrets; write_server_env")"; rc=$?
expect "gateway: InHouseCloud's private-network JWKS is accepted" [ "$rc" -eq 0 ]
expect "gateway: JWKS URL in env" grep -qx "IHO_GATEWAY_JWKS_URL='http://mcp:8090/.well-known/jwks.json'" "$IHO_SERVER_ENV"
for bad in 'http://gateway.test' 'https://user@gateway.test' 'https://gateway.test?bad=1' 'https://gateway.test:bad' 'https://gateway.test/#bad'; do
  out="$(lib "parse_conf '$T/a.conf'; GATEWAY_ISSUER='$bad'; validate_conf")"; rc=$?
  expect "gateway: unsafe issuer rejected ($bad)" [ "$rc" -ne 0 ]
  expect "gateway: error names issuer ($bad)" contains "$out" GATEWAY_ISSUER
done
for key in GATEWAY_AUDIENCE GATEWAY_SCOPE; do
  out="$(lib "parse_conf '$T/a.conf'; $key=' '; validate_conf")"; rc=$?
  expect "gateway: empty $key rejected when enabled" [ "$rc" -ne 0 ]
  expect "gateway: error names $key" contains "$out" "$key"
done
out="$(lib "parse_conf '$T/a.conf'; GATEWAY_SCOPE='two scopes'; validate_conf")"; rc=$?
expect "gateway: one scope only" [ "$rc" -ne 0 ]
out="$(lib "parse_conf '$T/a.conf'; GATEWAY_ISSUER=''; validate_conf; resolve_secrets; write_server_env; COMMIT=test; IMAGE_TAG=test; print_plan")"; rc=$?
expect "gateway: door is optional" [ "$rc" -eq 0 ]
expect "gateway: disabling clears the env issuer" grep -qx "IHO_GATEWAY_ISSUER=''" "$IHO_SERVER_ENV"
expect "gateway: disabling clears the env audience" grep -qx "IHO_GATEWAY_AUDIENCE=''" "$IHO_SERVER_ENV"
expect "gateway: plan says off" contains "$out" "MCP gateway       : off"
out="$(lib 'AUTH_PROVIDER=iht; HTTPS_MODE=local; COMMIT=test; PUBLIC_URL=https://hosted.example.com; GATEWAY_ISSUER=https://gateway.test; check() { echo "CHECK $2"; }; run_smoke')"
expect "gateway: configured smoke is included" contains "$out" "CHECK s_gateway_401"
expect "gateway: /mcp smoke still runs" contains "$out" "CHECK s_mcp_401"
out="$(lib 'AUTH_PROVIDER=iht; HTTPS_MODE=local; COMMIT=test; PUBLIC_URL=https://hosted.example.com; check() { echo "CHECK $2"; }; run_smoke')"
expect "gateway: disabled smoke is skipped" lacks "$out" "CHECK s_gateway_401"
out="$(lib 'https_curl() { echo "$1" > "$IHO_STATE_DIR.calls"; printf "{\"error\":{\"code\":\"unauthorized\",\"message\":\"A token is required.\"}}\n401"; }; s_gateway_401; cat "$IHO_STATE_DIR.calls"')"; rc=$?
expect "gateway: smoke accepts a provider JSON 401" [ "$rc" -eq 0 ]
expect "gateway: smoke uses the door path" contains "$out" "/api/internal/mcp/v1/tools"
for response in '{"error":{"code":"unauthorized","message":"Sign in"}}\n403' '<html>SSO</html>\n401' '{}\n401'; do
  out="$(lib "https_curl() { printf '%b' '$response'; }; s_gateway_401")"; rc=$?
  expect "gateway: smoke rejects wrong status or body ($response)" [ "$rc" -ne 0 ]
done
lib "parse_conf '$T/a.conf'; validate_conf; mkdir -p '$IHO_STATE_DIR'; write_conf '$IHO_STATE_DIR/install.conf'" >/dev/null
out="$(cd "$ROOT" && bash ./install.sh status --json 2>/dev/null)"; rc=$?
expect "gateway: JSON status runs" [ "$rc" -eq 0 ]
expect "gateway: JSON status includes issuer" contains "$out" '"gateway_issuer": "https://internal-mcp.example.com"'
expect "gateway: JSON status includes audience and scope" contains "$out" '"gateway_scope": "inhouseos.tools"'
out="$(cd "$ROOT" && bash ./install.sh status 2>&1)"
expect "gateway: human status includes config" contains "$out" "audience inhouseos.internal-mcp; scope inhouseos.tools"

# ---------------------------------------------------------------- write-grant path rule (LAB-151)
fresh writegrant
conf "$T/a.conf" "${BASE_CONF[@]}" "WRITE_GRANT_PATHS=processos/**/*.md, *.md,!CLAUDE.md" "WRITE_GRANT_DELETES=False"
out="$(lib "parse_conf '$T/a.conf'; validate_conf; resolve_secrets; write_server_env; COMMIT=test; IMAGE_TAG=test; print_plan")"; rc=$?
expect "write grants: answers validate and write" [ "$rc" -eq 0 ]
expect "write grants: paths in env" grep -qx "IHO_WRITE_GRANT_PATHS='processos/\*\*/\*.md,\*.md,!CLAUDE.md'" "$IHO_SERVER_ENV"
expect "write grants: deletes in env" grep -qx "IHO_WRITE_GRANT_DELETES='false'" "$IHO_SERVER_ENV"
expect "write grants: plan shows the rule" contains "$out" "write grants      : paths processos/**/*.md,*.md,!CLAUDE.md; deletes false"
out="$(lib "parse_conf '$T/a.conf'; WRITE_GRANT_DELETES=maybe; validate_conf")"; rc=$?
expect "write grants: deletes must be true or false" [ "$rc" -ne 0 ]
out="$(lib "parse_conf '$T/a.conf'; WRITE_GRANT_PATHS='a/\$(x)'; validate_conf")"; rc=$?
expect "write grants: odd characters refused" [ "$rc" -ne 0 ]
out="$(lib "conf '$T/b.conf' \"\${BASE_CONF[@]}\"; parse_conf '$T/b.conf'; validate_conf; resolve_secrets; write_server_env; COMMIT=test; IMAGE_TAG=test; print_plan")"; rc=$?
expect "write grants: off by default" [ "$rc" -eq 0 ]
expect "write grants: default allows deletes" grep -qx "IHO_WRITE_GRANT_DELETES='true'" "$IHO_SERVER_ENV"
expect "write grants: default plan is silent" lacks "$out" "write grants      :"

# ---------------------------------------------------------------- tracker screens (LAB-152)
fresh trackerweb
conf "$T/a.conf" "${BASE_CONF[@]}" "TRACKER_WEB=True" "TRACKER_ADMIN_EMAILS=Ana@Example.com, ceo@example.com"
out="$(lib "parse_conf '$T/a.conf'; validate_conf; resolve_secrets; write_server_env; COMMIT=test; IMAGE_TAG=test; print_plan")"; rc=$?
expect "tracker web: answers validate and write" [ "$rc" -eq 0 ]
expect "tracker web: on in env" grep -qx "IHO_TRACKER_WEB='true'" "$IHO_SERVER_ENV"
expect "tracker web: own tracker admins in env" grep -qx "IHO_TRACKER_ADMIN_EMAILS='ana@example.com,ceo@example.com'" "$IHO_SERVER_ENV"
expect "tracker web: plan shows the screens" contains "$out" "tracker screens   :"
out="$(lib "parse_conf '$T/a.conf'; TRACKER_WEB=maybe; validate_conf")"; rc=$?
expect "tracker web: must be true or false" [ "$rc" -ne 0 ]
# TRACKER_WEB through iht: the screens sign in at iht's OpenID provider with the client iht made
conf "$T/iht.conf" "HTTPS_MODE=local" "AUTH_PROVIDER=iht" "ADMIN_EMAILS=ana@example.com" "LOCAL_PORT=8765" \
  "TRACKER_WEB=true" "OIDC_CLIENT_ID=iht-client_42" "OIDC_CLIENT_SECRET_FILE=$WORK/secret"
out="$(lib "parse_conf '$T/iht.conf'; validate_conf; resolve_secrets; write_server_env; echo \"R=\$REDIRECT_URI\"; COMMIT=test; IMAGE_TAG=test; print_plan")"; rc=$?
expect "tracker web + iht: answers validate and write" [ "$rc" -eq 0 ]
expect "tracker web + iht: callback on this instance" contains "$out" "R=http://127.0.0.1:8765/oauth/callback"
expect "tracker web + iht: still iht mode" grep -qx "IHO_AUTH_MODE='iht'" "$IHO_SERVER_ENV"
expect "tracker web + iht: login at iht" grep -qx "IHO_OIDC_ISSUER='https://inhouse.technology'" "$IHO_SERVER_ENV"
expect "tracker web + iht: generic provider" grep -qx "IHO_OIDC_PROVIDER='oidc'" "$IHO_SERVER_ENV"
expect "tracker web + iht: client id" grep -qx "IHO_OIDC_CLIENT_ID='iht-client_42'" "$IHO_SERVER_ENV"
expect "tracker web + iht: secret from the file" grep -qx "IHO_OIDC_CLIENT_SECRET='$SECRET'" "$IHO_SERVER_ENV"
expect "tracker web + iht: plan names the iht sign-in" contains "$out" "tracker sign-in   : at https://inhouse.technology"
expect "tracker web + iht: plan never prints the secret" lacks "$out" "$SECRET"
out="$(lib "parse_conf '$T/iht.conf'; OIDC_CLIENT_ID=; validate_conf")"; rc=$?
expect "tracker web + iht: needs the client id" [ "$rc" -ne 0 ]
expect "tracker web + iht: the message names it" contains "$out" "OIDC_CLIENT_ID is required"
out="$(lib "parse_conf '$T/iht.conf'; rm -f '$IHO_SERVER_ENV'; OIDC_CLIENT_SECRET_FILE=; validate_conf; resolve_secrets")"; rc=$?
expect "tracker web + iht: needs the secret" [ "$rc" -ne 0 ]
out="$(lib "parse_conf '$T/iht.conf'; TRACKER_WEB=false; validate_conf; resolve_secrets; write_server_env; echo \"R=\$REDIRECT_URI\"")"; rc=$?
expect "tracker web off + iht: client answers dropped" [ "$rc" -eq 0 ]
expect "tracker web off + iht: no callback" contains "$out" "R="
expect "tracker web off + iht: no client in env" grep -qx "IHO_OIDC_CLIENT_ID=''" "$IHO_SERVER_ENV"
expect "tracker web off + iht: no secret in env" grep -qx "IHO_OIDC_CLIENT_SECRET=''" "$IHO_SERVER_ENV"
out="$(lib "conf '$T/b.conf' \"\${BASE_CONF[@]}\"; parse_conf '$T/b.conf'; validate_conf; resolve_secrets; write_server_env; COMMIT=test; IMAGE_TAG=test; print_plan")"; rc=$?
expect "tracker web: off by default" grep -qx "IHO_TRACKER_WEB='false'" "$IHO_SERVER_ENV"
expect "tracker web: tracker admins default to the admins" grep -qx "IHO_TRACKER_ADMIN_EMAILS='$(grep -m1 '^ADMIN_EMAILS=' "$T/b.conf" | cut -d= -f2- | tr '[:upper:]' '[:lower:]' | tr -d ' ')'" "$IHO_SERVER_ENV"
expect "tracker web: default plan is silent" lacks "$out" "tracker screens   :"

# ---------------------------------------------------------------- personal agents (Agents plan)
fresh personalagents
conf "$T/a.conf" "${BASE_CONF[@]}" "PERSONAL_AGENTS=True"
out="$(lib "parse_conf '$T/a.conf'; validate_conf; resolve_secrets; write_server_env")"; rc=$?
expect "personal agents: answers validate and write" [ "$rc" -eq 0 ]
expect "personal agents: on in env" grep -qx "IHO_PERSONAL_AGENTS='true'" "$IHO_SERVER_ENV"
out="$(lib "parse_conf '$T/a.conf'; PERSONAL_AGENTS=maybe; validate_conf")"; rc=$?
expect "personal agents: must be true, false or empty" [ "$rc" -ne 0 ]
out="$(lib "conf '$T/b.conf' \"\${BASE_CONF[@]}\"; parse_conf '$T/b.conf'; validate_conf; resolve_secrets; write_server_env")"; rc=$?
expect "personal agents: empty keeps what server/.env says" grep -qx "IHO_PERSONAL_AGENTS='true'" "$IHO_SERVER_ENV"
conf "$T/c.conf" "${BASE_CONF[@]}" "PERSONAL_AGENTS=false"
out="$(lib "parse_conf '$T/c.conf'; validate_conf; resolve_secrets; write_server_env")"; rc=$?
expect "personal agents: false turns them off" grep -qx "IHO_PERSONAL_AGENTS='false'" "$IHO_SERVER_ENV"
conf "$T/t.conf" "${BASE_CONF[@]}" "OIDC_TRUST_MISSING_EMAIL_VERIFIED=True"
out="$(lib "parse_conf '$T/t.conf'; validate_conf; resolve_secrets; write_server_env")"; rc=$?
expect "trust missing email_verified: on in env" grep -qx "IHO_OIDC_TRUST_MISSING_EMAIL_VERIFIED='true'" "$IHO_SERVER_ENV"
out="$(lib "parse_conf '$T/t.conf'; OIDC_TRUST_MISSING_EMAIL_VERIFIED=maybe; validate_conf")"; rc=$?
expect "trust missing email_verified: only true, false or empty" [ "$rc" -ne 0 ]
conf "$T/s.conf" "${BASE_CONF[@]}" "SESSION_DAYS= 07 "
out="$(lib "parse_conf '$T/s.conf'; validate_conf; resolve_secrets; write_server_env")"; rc=$?
expect "session days: written to env as a number" grep -qx "IHO_SESSION_DAYS='7'" "$IHO_SERVER_ENV"
out="$(lib "conf '$T/s2.conf' \"\${BASE_CONF[@]}\"; parse_conf '$T/s2.conf'; validate_conf; resolve_secrets; write_server_env")"; rc=$?
expect "session days: empty keeps what server/.env says" grep -qx "IHO_SESSION_DAYS='7'" "$IHO_SERVER_ENV"
out="$(lib "parse_conf '$T/s.conf'; SESSION_DAYS=30d; validate_conf")"; rc=$?
expect "session days: only a number" [ "$rc" -ne 0 ]

# ---------------------------------------------------------------- disk: build cache never fills a small disk
# A 20 GiB hosted machine had 9.4 GB of build cache; the next update stopped at the preflight.
# Fake Docker: $T/free is the free KiB; a prune adds FREED (or FREED_ALL with -a) to it.
fresh disk
mkdir -p "$IHO_STATE_DIR"
printf "LAST_IMAGE_TAG='1111bbbb1111'\nPREVIOUS_IMAGE_TAG='2222cccc2222'\n" > "$IHO_STATE_DIR/state.env"
disk_lib() { # disk_lib FREE_KIB FREED FREED_ALL 'commands'
  rm -f "$T/docker.calls"; echo "$1" > "$T/free"
  lib "HTTPS_MODE=local; LOCAL_PORT=8765; IMAGE_TAG=0000aaaa0000;
  kb_free() { cat '$T/free'; }; docker_root() { echo /var/lib/docker; }
  docker() { echo \"docker \$*\" >> '$T/docker.calls'
    case \"\$1 \${2:-}\" in
      'builder prune') local f; f=\$(cat '$T/free'); [ \"\${3:-}\" = -af ] && f=\$((f + $3)) || f=\$((f + $2)); echo \$f > '$T/free' ;;
      'images iho-server') printf '%s\n' 0000aaaa0000 1111bbbb1111 2222cccc2222 3333dddd3333 4444eeee4444 '<none>' ;;
      'inspect -f') echo iho-server:1111bbbb1111 ;;
    esac; return 0; }
  $4"
}
out="$(disk_lib 4194304 7654604 0 'prune_disk')"; rc=$?
expect "prune: never fails" [ "$rc" -eq 0 ]
expect "prune: removes the unused build cache" grep -qx "docker builder prune -f" "$T/docker.calls"
expect "prune: keeps the cache of the current image by default" not grep -q "builder prune -af" "$T/docker.calls"
expect "prune: removes superseded iho-server tags" grep -qx "docker rmi iho-server:3333dddd3333" "$T/docker.calls"
expect "prune: removes every superseded tag" grep -qx "docker rmi iho-server:4444eeee4444" "$T/docker.calls"
expect "prune: keeps the running image" not grep -q "rmi iho-server:1111bbbb1111" "$T/docker.calls"
expect "prune: keeps the rollback image" not grep -q "rmi iho-server:2222cccc2222" "$T/docker.calls"
expect "prune: keeps this checkout's image" not grep -q "rmi iho-server:0000aaaa0000" "$T/docker.calls"
expect "prune: removes only this product's untagged images" grep -qx "docker image prune -f --filter label=org.inhouseos.commit" "$T/docker.calls"
expect "prune: never removes other products, volumes or containers" not grep -Eq "iha-server|cloudflared|caddy|volume|system prune|container|<none>| rm " "$T/docker.calls"
expect "prune: logs what it freed" contains "$out" "freed 7475 MiB; 11.3 GiB free for Docker in /var/lib/docker"
out="$(disk_lib 4194304 0 9000000 'prune_disk all')"
expect "prune all: also drops the cache in use" grep -qx "docker builder prune -af" "$T/docker.calls"
expect "prune all: says so" contains "$out" "build cache (all of it)"

out="$(disk_lib 4194304 7654604 0 'preflight')"; rc=$?
expect "preflight: low disk with build cache passes after a prune" [ "$rc" -eq 0 ]
expect "preflight: says why it prunes" contains "$out" "only 4.0 GiB free for Docker in /var/lib/docker; pruning the build cache"
expect "preflight: reports the space after the prune" contains "$out" "disk: 11 GiB free for Docker"
expect "preflight: one prune was enough" not grep -q "builder prune -af" "$T/docker.calls"
out="$(disk_lib 4194304 0 0 'preflight')"; rc=$?
expect "preflight: still short after pruning fails" [ "$rc" -ne 0 ]
expect "preflight: tried all the cache before failing" grep -qx "docker builder prune -af" "$T/docker.calls"
expect "preflight: says to grow the disk" contains "$out" "needs 5 GiB (build cache already pruned: grow the disk)"
out="$(disk_lib 4194304 0 2000000 'preflight')"; rc=$?
expect "preflight: the cold-cache prune can be what passes" [ "$rc" -eq 0 ]
out="$(disk_lib 4194304 7654604 0 'MODE=plan; preflight')"; rc=$?
expect "preflight --plan: never prunes" not grep -q "prune" "$T/docker.calls"
expect "preflight --plan: reports the shortage" contains "$out" "only 4 GiB free for Docker"
out="$(disk_lib 20971520 7654604 0 'preflight')"; rc=$?
expect "preflight: enough disk prunes nothing" not grep -q "prune" "$T/docker.calls"
expect "preflight: enough disk passes" [ "$rc" -eq 0 ]
out="$(cd "$ROOT" && bash ./install.sh prune 2>&1)"; rc=$?
expect "prune command: needs a reachable Docker" [ "$rc" -ne 0 ]
expect "prune command: says so" contains "$out" "Docker is not reachable"
out="$(cd "$ROOT" && bash ./install.sh --all --plan 2>&1)"; rc=$?
expect "--all only goes with prune" contains "$out" "--all goes with prune"
expect "the installer prunes after every successful install" grep -Eq '^  prune_disk$' "$ROOT/install.sh"

echo
echo "$PASS passed, $FAILS failed"
[ "$FAILS" -eq 0 ]
