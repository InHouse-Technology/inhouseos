#!/usr/bin/env python3
"""install.sh doctor: stdlib-only host diagnostics, with explicit safe repairs."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import ssl
import subprocess
import sys
import time


def read_env(path):
    values = {}
    try:
        for line in path.read_text().splitlines():
            line = line.strip()
            if line.startswith("export "):
                line = line[7:]
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            value = value.strip()
            if value[:1] in ("'", '"'):
                try:
                    value = shlex.split(value, comments=True)[0]
                except (ValueError, IndexError):
                    pass
            else:
                value = re.split(r"\s+#", value, maxsplit=1)[0].rstrip()
            values[key.strip()] = value
    except FileNotFoundError:
        pass
    return values


def run(args, cwd=None, timeout=20):
    try:
        p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except (OSError, subprocess.TimeoutExpired):
        return 1, "", "command unavailable or timed out"


def check(status, detail, evidence=(), repair=None, action=""):
    result = dict(status=status, detail=detail, evidence=list(evidence))
    if status != "ok":
        result.update(action=action or (repair["command"] if repair else "./install.sh status"), runbook="docs/doctor.md")
        if repair:
            result["repair"] = repair
    return result


def repair(rid, description, command, safe=True):
    return dict(id=rid, description=description, safe=safe, command=command)


GIB = 1024 ** 3
UPDATE_NEEDS = 5 * GIB  # install.sh's preflight: free space Docker needs to build an update
PRUNE_FROM = GIB  # reclaimable build cache worth a warning and a prune


def docker_size(text):
    """Bytes of a `docker system df` size such as '7.312GB' or '1.2GB (40%)' (decimal units)."""
    m = re.match(r"\s*([0-9.]+)\s*([kKMGTP]?)B", text or "")
    if not m:
        return None
    return int(float(m[1]) * 1000 ** " KMGTP".index(m[2].upper() or " "))


class Doctor:
    names = ("install-state", "running-commit", "server-container", "local-health", "public-health",
             "https", "disk", "memory", "backup-age", "search-log", "brain-access")

    def __init__(self, args):
        self.args = args
        self.root = args.root.resolve()
        self.state_dir = args.state_dir.resolve()
        self.args.server_env = args.server_env.resolve()
        self.args.answers = args.answers.resolve()
        self.secrets = []
        self.messages = []
        self.refresh()
        self.load_secrets()

    def refresh(self):
        self.state = read_env(self.state_dir / "state.env")
        self.conf = read_env(self.args.answers)
        self.env = read_env(self.args.server_env)
        rc, sha, _ = run(["git", "-C", str(self.root), "rev-parse", "HEAD"])
        self.commit = sha if not rc and sha else "unknown"
        rc, dirty, _ = run(["git", "-C", str(self.root), "status", "--porcelain", "--untracked-files=no"])
        if not rc and dirty:
            self.commit += "-dirty"

    def commits(self):
        known = {self.commit.removesuffix("-dirty"), self.state.get("INSTALLED_COMMIT", "")}
        return {c for c in known if re.fullmatch(r"[0-9a-f]{40,64}", c or "")}

    def load_secrets(self):
        for path in (self.args.server_env, self.state_dir / "tunnel.env"):
            self.secrets.extend(v for v in read_env(path).values() if len(v) >= 8)

    def redact(self, obj):
        if isinstance(obj, str):
            for value in sorted(set(self.secrets), key=len, reverse=True):
                obj = obj.replace(value, "[redacted]")
            obj = re.sub(r"(?:eyJ|ghp_|gho_|sk-)[A-Za-z0-9_./+=-]+", "[redacted]", obj)
            # A full commit looks like a token; the commits this report names are not secrets.
            return re.sub(r"(?<![A-Za-z0-9])[A-Za-z0-9+/=_-]{32,}(?![A-Za-z0-9])",
                          lambda m: m.group() if m.group() in self.commits() else "[redacted]", obj)
        if isinstance(obj, list):
            return [self.redact(v) for v in obj]
        if isinstance(obj, dict):
            return {k: self.redact(v) for k, v in obj.items()}
        return obj

    def inspect(self, name="iho"):
        rc, out, err = run(["docker", "inspect", name])
        if not rc:
            try:
                return json.loads(out)[0], ""
            except (ValueError, IndexError, TypeError):
                pass
        return None, (err or out or "container unavailable")[:1000]

    def exec_json(self, args):
        rc, out, err = run(["docker", "exec", "-e", "PYTHONDONTWRITEBYTECODE=1", "iho", *args])
        if not rc:
            try:
                return json.loads(out), ""
            except ValueError:
                pass
        return None, (err or out or "diagnostic unavailable")[:1000]

    def docker_reason(self):
        return "Docker missing" if not shutil.which("docker") else ""

    def unavailable(self, error):
        return any(s in error.lower() for s in ("is not running", "no such container", "cannot connect to the docker daemon", "permission denied while trying to connect"))

    def apply(self):
        return repair("apply-checkout", "update to the checkout (snapshot first, data kept)",
                      "./install.sh --apply --no-pull --yes --non-interactive", self.commit != "unknown" and not self.commit.endswith("-dirty"))

    def rerun(self):
        installed = self.state.get("INSTALLED_COMMIT")
        command = (self.apply()["command"] if installed and installed != self.commit else
                   "./install.sh --non-interactive --yes")
        return repair("rerun-install", "continue installation from what exists, data kept", command,
                      self.commit != "unknown" and not ("--apply" in command and self.commit.endswith("-dirty")))

    def active_installer(self):
        _, out, _ = run(["ps", "-eo", "pid=,args="])
        for line in out.splitlines():
            try:
                pid, args = line.strip().split(None, 1)
                words = shlex.split(args)
                if "doctor" in words:
                    continue
                for word in words:
                    if Path(word).name != "install.sh":
                        continue
                    base = Path(os.readlink(f"/proc/{pid}/cwd")) if not Path(word).is_absolute() else self.root
                    if (base / word).resolve() == self.root / "install.sh":
                        return True
            except (ValueError, OSError):
                continue
        return False

    def install_state(self):
        if not (self.state_dir / "state.env").is_file():
            return check("fail", "not installed here (no state file)", action="./install.sh")
        status = self.state.get("STATUS", "unknown")
        if status == "completed":
            return check("ok", "installation completed")
        if status == "running" and self.active_installer():
            return check("warn", "installation is running for this checkout", action="./install.sh status")
        detail = ("installation failed at FAILED_STAGE=" + self.state.get("FAILED_STAGE", "unknown")
                  if status == "failed" else "interrupted installation (no installer running)" if status == "running"
                  else "installation status is " + status)
        return check("fail", detail, repair=self.rerun())

    def running_commit(self):
        installed = self.state.get("INSTALLED_COMMIT", "")
        if not installed:
            return "no installed commit yet"
        if self.commit == "unknown":
            return "checkout commit unavailable (git missing or not a git checkout)"
        if self.docker_reason():
            return self.docker_reason()
        container, err = self.inspect()
        image = (container or {}).get("Config", {}).get("Image", "")
        tag = image.rsplit(":", 1)[-1]
        expected_tag = installed[:12] + ("-dirty" if installed.endswith("-dirty") else "")
        mismatch = self.commit != installed or tag not in (installed, expected_tag) or self.commit == "unknown"
        dirty = self.commit.endswith("-dirty") or tag.endswith("-dirty")
        proposed = self.apply()
        if dirty:
            proposed["safe"] = False
        return check("warn" if mismatch or dirty else "ok",
                     "dirty checkout or image; review edits before applying" if dirty else
                     f"checkout {self.commit[:12]} differs from installed {installed[:12]} or image {tag[:12] or 'unavailable'}" if mismatch else "checkout, state and running image agree",
                     [f"state INSTALLED_COMMIT={installed}", f"checkout={self.commit}", f"image={image or err}"], proposed)

    def server_container(self):
        if self.docker_reason():
            return check("fail", "Docker missing on an installed box", action="Install Docker, then ./install.sh") if self.state else self.docker_reason()
        container, err = self.inspect()
        if container is None:
            return check("fail", "iho container unavailable", [err], self.rerun())
        state = container.get("State", {})
        healthy = state.get("Health", {}).get("Status")
        good = state.get("Running") is True and healthy in (None, "healthy")
        return check("ok" if good else "fail", "iho running" if good else "iho stopped or unhealthy",
                     [f"running={state.get('Running')}; health={healthy or 'no healthcheck'}; restart_count={container.get('RestartCount', 0)}"], self.rerun())

    def health(self, public=False):
        if not shutil.which("curl"):
            return "curl missing"
        url = (self.conf.get("PUBLIC_URL") or self.env.get("IHO_PUBLIC_URL")) if public else "http://127.0.0.1:" + self.conf.get("LOCAL_PORT", "8080")
        if not url:
            return check("fail", "PUBLIC_URL is not configured", action="./install.sh --reconfigure")
        rc, out, _ = run(["curl", "-sS", "--max-time", "10" if public else "5", "-w", "\n%{http_code}", url.rstrip("/") + "/health"], timeout=12)
        body, _, code = out.rpartition("\n")
        evidence = [f"HTTP status={code if code.isdigit() else 'no response'}"]
        if rc or code != "200":
            return check("fail", ("public" if public else "local") + " /health did not answer 200", evidence,
                         action="./install.sh smoke")
        if not public:
            try:
                payload = json.loads(body)
                commit = payload.get("commit_sha") or payload.get("commit")
            except (ValueError, AttributeError):
                commit = None
            if commit:
                evidence.append(f"health commit={commit}")
                if commit != self.state.get("INSTALLED_COMMIT"):
                    return check("fail", "local health commit differs from INSTALLED_COMMIT", evidence,
                                 action="./install.sh --apply --no-pull --yes --non-interactive")
        return check("ok", ("public" if public else "local") + " /health answered 200", evidence)

    def https(self):
        mode = self.conf.get("HTTPS_MODE", "local")
        if mode == "local":
            return "HTTPS_MODE=local"
        if self.docker_reason():
            return self.docker_reason()
        name = "iho-cloudflared" if mode == "tunnel" else "iho-caddy"
        container, err = self.inspect(name)
        if not container or not container.get("State", {}).get("Running"):
            return check("fail", name + " is not running", [err] if err else [], action="./install.sh --non-interactive --yes")
        if mode == "caddy" and self.conf.get("CADDY_TLS", "acme") == "acme":
            if not shutil.which("openssl"):
                return "openssl missing; cannot inspect ACME certificate expiry"
            host = self.conf.get("IHO_HOSTNAME", "")
            # subprocess input closes stdin; only the certificate is passed to x509.
            try:
                peer = subprocess.run(["openssl", "s_client", "-connect", "127.0.0.1:443", "-servername", host],
                                      input="", capture_output=True, text=True, timeout=10)
                cert = subprocess.run(["openssl", "x509", "-noout", "-enddate"], input=peer.stdout,
                                      capture_output=True, text=True, timeout=5)
                expiry = cert.stdout.strip().split("=", 1)[1]
                days = (ssl.cert_time_to_seconds(expiry) - time.time()) / 86400
            except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
                return check("fail", "cannot read ACME certificate expiry", action="docker logs iho-caddy")
            return check("fail" if days <= 0 else "warn" if days <= 14 else "ok",
                         f"ACME certificate expires in {days:.1f} days", ["notAfter=" + expiry], action="docker logs iho-caddy")
        return check("ok", name + " is running")

    def docker_disk(self):
        """Docker's root dir, its free bytes, and the build cache as (size, reclaimable) bytes; None when unknown."""
        rc, root, _ = run(["docker", "info", "-f", "{{.DockerRootDir}}"])
        free = None
        if not rc and root:
            try:
                free = shutil.disk_usage(root).free
            except OSError:
                pass
        cache = None
        rc, out, _ = run(["docker", "system", "df", "--format", "{{json .}}"], timeout=60)
        for line in out.splitlines() if not rc else ():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get("Type") == "Build Cache":
                size, reclaimable = docker_size(row.get("Size")), docker_size(row.get("Reclaimable"))
                if size is not None and reclaimable is not None:
                    cache = (size, reclaimable)
        return root if not rc else "", free, cache

    def disk(self):
        if self.docker_reason():
            return self.docker_reason()
        data, err = self.exec_json(["python3", "-c", "import os,json; print(json.dumps({p:os.statvfs(p).f_bavail*os.statvfs(p).f_frsize for p in ('/data','/backups')}))"])
        if data is None and not self.unavailable(err):
            return check("fail", "cannot inspect data and backup filesystems", [err], action="docker inspect iho")
        root, docker_free, cache = self.docker_disk()
        if data is None and docker_free is None and cache is None:
            return "container unavailable; cannot inspect filesystems"
        statuses, details, evidence = [], [], []
        if data is not None:
            free = min(data.values()) / GIB
            statuses.append("fail" if free < 2 else "warn" if free < 10 else "ok")
            details.append(f"least free space: {free:.1f} GiB")
            evidence += [f"{p}: {n / GIB:.1f} GiB free" for p, n in data.items()]
        if docker_free is not None:
            evidence.append(f"Docker root {root}: {docker_free / GIB:.1f} GiB free; an update needs {UPDATE_NEEDS // GIB} GiB")
            if docker_free < UPDATE_NEEDS:
                statuses.append("warn")
                details.append(f"{docker_free / GIB:.1f} GiB free for Docker; an update needs {UPDATE_NEEDS // GIB} GiB")
        prunable = cache is not None and cache[1] >= PRUNE_FROM
        if cache is not None:
            evidence.append(f"build cache: {cache[0] / 1e9:.1f} GB, {cache[1] / 1e9:.1f} GB reclaimable")
            if prunable:
                statuses.append("warn")
                details.append(f"{cache[1] / 1e9:.1f} GB of Docker build cache can be pruned")
        status = "fail" if "fail" in statuses else "warn" if "warn" in statuses else "ok"
        proposed = repair("prune-build-cache", "remove unused Docker build cache and old iho-server images; never volumes, running images or other products",
                          "./install.sh prune") if prunable else None
        return check(status, "; ".join(details) or "free space unknown", evidence, proposed,
                     action="" if proposed else "df -h; ./install.sh copy-backups /path/to/off-host-copy")

    def memory(self):
        if not sys.platform.startswith("linux"):
            return "MemAvailable requires Linux /proc/meminfo"
        fields = dict((line.split(":")[0], int(line.split()[1])) for line in Path("/proc/meminfo").read_text().splitlines())
        if "MemAvailable" not in fields:
            return "kernel does not report MemAvailable"
        pct = fields["MemAvailable"] * 100 / fields["MemTotal"]
        return check("fail" if pct < 3 else "warn" if pct < 10 else "ok", f"MemAvailable is {pct:.1f}%",
                     [f"MemAvailable={fields['MemAvailable']} KiB; MemTotal={fields['MemTotal']} KiB"], action="free -h")

    def backup_age(self):
        if self.docker_reason():
            return self.docker_reason()
        code = "import pathlib,json; from iho.config import get_settings; p=get_settings().backup_dir; print(json.dumps({'newest':max((f.stat().st_mtime for f in p.glob('iho-backup-*.tar.gz')),default=None) if p else None}))"
        data, err = self.exec_json(["python3", "-c", code])
        proposed = repair("backup-now", "write a snapshot with scheduled retention", "docker exec iho iho backup-now")
        if data is None:
            if self.unavailable(err):
                return "container unavailable; cannot inspect its private snapshots"
            return check("fail", "cannot inspect snapshots", [err], proposed)
        newest = data.get("newest")
        if newest is None:
            return check("fail", "no snapshots in BACKUP_DIR", repair=proposed)
        hours = (time.time() - newest) / 3600
        return check("fail" if hours > 72 else "warn" if hours > 36 else "ok", f"newest snapshot is {hours:.1f} hours old",
                     ["BACKUP_DIR=" + (self.conf.get("BACKUP_DIR") or "Docker volume iho_iho-backups")], proposed)

    def search_log(self):
        if self.env.get("IHO_SEARCH_LOG_ENABLED", "true").lower() in ("false", "0", "no", "off"):
            return "search log disabled in server/.env"
        if self.docker_reason():
            return self.docker_reason()
        code = "import json; from iho.config import get_settings; from iho.diagnostics import search_log_status; s=get_settings(); print(json.dumps(search_log_status(s.data_dir,s.search_log_retention_days)))"
        data, err = self.exec_json(["python3", "-c", code])
        if data is None:
            if self.unavailable(err) or "No module named 'iho.diagnostics'" in err:
                return "container unavailable or running image lacks read-only search log status; apply checkout first"
            return check("fail", "search log status unavailable", [err], action="docker logs iho")
        return check("warn" if data["expired_rows"] else "ok", f"{data['expired_rows']} search log rows beyond retention",
                     [f"retention_days={data['retention_days']}", "server/src/iho/search_log.py:_db prunes on record/search_gaps access"],
                     action="Use the admin search_gaps tool; server/src/iho/search_log.py:_db prunes on access")

    def brain_access(self):
        if self.docker_reason():
            return self.docker_reason()
        code = "import json; from iho.config import get_settings; from iho.diagnostics import brain_access_status; print(json.dumps(brain_access_status(get_settings().data_dir)))"
        data, err = self.exec_json(["python3", "-c", code])
        if data is None:
            if self.unavailable(err) or "brain_access_status" in err:
                return "container unavailable or running image lacks brain access status; apply checkout first"
            return check("fail", "brain access status unavailable", [err], action="docker logs iho")
        left = any(data.values())
        return check("warn" if left else "ok",
                     "shared brains, groups or read grants left from before; they grant nothing now" if left else
                     "only the Playbook's write grants are configured",
                     [f"{k}={v}" for k, v in data.items()],
                     action="Admins: brain_grants lists inactive grants; redo group write grants per person with "
                            "brain_grant, then brain_revoke the old ones (docs/doctor.md#brain-access)")

    def evaluate(self, name):
        try:
            if name not in ("install-state", "memory") and not (self.state_dir / "state.env").is_file():
                return "not installed here (no installation state)"
            if name == "local-health":
                return self.health()
            if name == "public-health":
                return self.health(public=True)
            return getattr(self, name.replace("-", "_"))()
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return check("fail", "diagnostic unavailable or invalid", action="./install.sh status")

    def backup_files(self):
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        dest = self.state_dir / "doctor-backups" / stamp
        paths = [p for p in self.state_dir.rglob("*") if p.is_file() and "doctor-backups" not in p.relative_to(self.state_dir).parts]
        if self.args.server_env.is_file():
            paths.append(self.args.server_env)
        for path in paths:
            try:
                relative = path.relative_to(self.root)
            except ValueError:
                relative = Path("external") / str(path).lstrip("/")
            target = dest / relative
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            # mkdir(parents=True) uses the umask for intermediate directories.
            for parent in (dest, *target.relative_to(dest).parents):
                directory = parent if parent == dest else dest / parent
                directory.chmod(0o700)
            shutil.copy2(path, target)
            target.chmod(0o600)
        return str(dest) if paths else None

    def attempt(self, proposed):
        backup = None
        try:
            # backup-now writes its own snapshot; a prune removes only Docker cache and old images
            if proposed["id"] not in ("backup-now", "prune-build-cache"):
                backup = self.backup_files()
            argv = shlex.split(proposed["command"])
            rc, out, err = run(argv, cwd=self.root, timeout=3600)
            # Capture all output; repair subprocesses never write directly to the terminal.
            self.refresh()
            self.load_secrets()
            snapshot = re.search(r"snapshot taken: ([^\n]+)", out + "\n" + err)
            if snapshot:
                backup = snapshot[1].strip()
            elif "--apply" in argv:
                backup = None  # The installer's data snapshot path was not printed.
            if proposed["id"] == "backup-now" and not rc:
                try:
                    result = json.loads(out)
                    if result.get("ok") is not True:
                        rc = 1
                except ValueError:
                    rc = 1
            return dict(ok=rc == 0, detail="repair completed" if not rc else "repair failed: " + (err or out or "command failed")[:1000], backup=backup)
        except OSError:
            return dict(ok=False, detail="backup failed; repair not run", backup=backup)

    def report(self):
        started = time.monotonic()
        checks, na = [], []
        attempted = False
        permitted = self.args.yes or (not self.args.json and sys.stdin.isatty() and sys.stderr.isatty())
        if self.args.fix and not permitted:
            self.messages.append("[!!] --fix without --yes and a terminal applies nothing; report only")
        for name in self.names:
            self.refresh()
            result = self.evaluate(name)
            if isinstance(result, str):
                na.append(dict(name=name, reason=result))
                continue
            proposed = result.get("repair")
            if self.args.fix and permitted and proposed and proposed["safe"]:
                installer = proposed["id"] in ("rerun-install", "apply-checkout")
                if installer and self.active_installer():
                    self.messages.append("[!!] installer already running; deferred " + proposed["id"])
                    checks.append(dict(name=name, **result))
                    continue
                approved = self.args.yes
                if not approved and not (installer and attempted):
                    prompt = self.redact("==> " + proposed["command"] + "? [y/N]: ")
                    print(prompt, end="", file=sys.stderr, flush=True)
                    approved = sys.stdin.readline().strip().lower() in ("y", "yes")
                if approved and not (installer and attempted):
                    attempted = attempted or installer
                    outcome = self.attempt(proposed)
                    result = self.evaluate(name)
                    if isinstance(result, str):
                        result = check("fail", "check unavailable after repair: " + result)
                    outcome["ok"] = outcome["ok"] and result["status"] == "ok"
                    if not outcome["ok"] and outcome["detail"] == "repair completed":
                        outcome["detail"] = "command completed but check still needs attention"
                    result["repaired"] = outcome
            checks.append(dict(name=name, **result))
        summary = {status: sum(c["status"] == status for c in checks) for status in ("ok", "warn", "fail")}
        summary.update(fix_now=summary["fail"], recommended=summary["warn"],
                       repaired=sum(c.get("repaired", {}).get("ok") is True for c in checks))
        return self.redact(dict(doctor_version=2, product="iho", mode="fix" if self.args.fix else "lint" if self.args.lint else "report",
                                generated_at=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                install_dir=str(self.root), commit=self.commit, duration_seconds=round(time.monotonic() - started, 3),
                                checks=checks, summary=summary, not_applicable=na))

    def human(self, report):
        for message in self.messages:
            print(self.redact(message), file=sys.stderr)
        print("==> InHouseOS doctor (" + report["mode"] + ")", file=sys.stderr)
        for c in report["checks"]:
            print({"ok": "[ok]", "warn": "[!!]", "fail": "[xx]"}[c["status"]], c["name"] + ":", c["detail"], file=sys.stderr)
            if self.args.verbose:
                for line in c["evidence"]:
                    print("    " + line, file=sys.stderr)
            if c.get("repair"):
                print("    repair " + c["repair"]["id"] + " (safe: " + str(c["repair"]["safe"]).lower() + "): " + c["repair"]["command"], file=sys.stderr)
        for c in report["not_applicable"]:
            print("    " + c["name"] + ": not_applicable: " + c["reason"], file=sys.stderr)
        for title, status in (("Fix now", "fail"), ("Recommended", "warn"), ("Repaired", None)):
            print("==> " + title, file=sys.stderr)
            selected = [c for c in report["checks"] if c.get("repaired", {}).get("ok") is True] if status is None else [c for c in report["checks"] if c["status"] == status]
            for c in selected:
                print("    " + c["name"] + ": " + (c["repaired"]["detail"] if status is None else c["detail"]), file=sys.stderr)
                if status:
                    print("    " + c["action"], file=sys.stderr)
            if not selected:
                print("    none", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("root", "state-dir", "server-env", "answers"):
        parser.add_argument("--" + flag, type=Path, required=True)
    for flag in ("json", "verbose", "lint", "fix", "yes"):
        parser.add_argument("--" + flag, action="store_true")
    args = parser.parse_args()
    if args.fix and args.lint:
        parser.error("--fix and --lint cannot be combined")
    doctor = Doctor(args)
    report = doctor.report()
    doctor.human(report)
    if args.json:
        print(json.dumps(report, indent=2))
    return 1 if report["summary"]["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
