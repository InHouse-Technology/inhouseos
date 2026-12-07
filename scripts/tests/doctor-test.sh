#!/usr/bin/env bash
# Fake install and command stubs: no Docker, network, or host changes.
#   bash scripts/tests/doctor-test.sh
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PYTHONDONTWRITEBYTECODE=1 python3 - "$ROOT" <<'PY'
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(sys.argv.pop())
SECRET = "fake-private-doctor-value-42"
OLD, NEW = "a1" * 20, "b2" * 20
STUB = r'''#!/usr/bin/env python3
import json, os, pathlib, sys, time
root = pathlib.Path(os.environ['DOCTOR_FAKE_ROOT'])
args = sys.argv[1:]
name = pathlib.Path(sys.argv[0]).name
fixture = json.loads((root / 'fixture.json').read_text())
state = dict(line.split('=',1) for line in (root / '.iho/state.env').read_text().replace("'",'').splitlines())
if name == 'git':
    print(fixture.get('dirty','') if 'status' in args else fixture['checkout'])
elif name == 'curl':
    print(json.dumps({'status':'ok','commit_sha':state.get('INSTALLED_COMMIT')}))
    print(fixture.get('http',200))
elif name == 'ps':
    if fixture.get('active'):
        print('12345 bash ' + str(root / 'install.sh'))
elif name == 'openssl':
    if args[0] == 'x509':
        print('notAfter='+time.strftime('%b %d %H:%M:%S %Y GMT',time.gmtime(time.time()+fixture.get('cert_days',30)*86400)))
    else:
        print('certificate placeholder')
elif name == 'install.sh':
    with (root / 'calls').open('a') as f:
        f.write(json.dumps(args)+'\n')
    if args == ['prune']:
        fixture['cache_gb'] = 0.2
        (root / 'fixture.json').write_text(json.dumps(fixture))
        sys.exit(0)
    if fixture.get('repair_failure'):
        print('repair failed',file=sys.stderr)
        sys.exit(1)
    (root / '.iho/state.env').write_text("STATUS='completed'\nINSTALLED_COMMIT='"+fixture['checkout']+"'\n")
    if '--apply' in args:
        print('[ok] snapshot taken: /backups/before-update.tar.gz',file=sys.stderr)
elif name == 'docker':
    if args[:3] == ['exec','-e','PYTHONDONTWRITEBYTECODE=1']:
        args = ['exec'] + args[3:]
    if args[0] == 'inspect':
        if '-f' in args and '{{.State.Running}}' in args:
            print('true' if fixture.get('running',True) else 'false')
            sys.exit(0)
        if '-f' in args and '{{.Config.Image}}' in args:
            print('iho-server:'+state['INSTALLED_COMMIT'][:12])
            sys.exit(0)
        if fixture.get('inspect_error'):
            print('engine error: '+fixture['secret'],file=sys.stderr)
            sys.exit(1)
        print(json.dumps([{'State':{'Running':fixture.get('running',True),'Health':{'Status':fixture.get('health','healthy')}},'Config':{'Image':'iho-server:'+fixture.get('image',state.get('INSTALLED_COMMIT','')[:12])},'RestartCount':3}]))
    elif args[:4] == ['exec','iho','iho','backup-now'] or args[0] == 'run':
        if args[0] == 'run':
            (root / 'offline-snapshot').write_text(json.dumps(args))
            if '--env-file' in args:
                env_file = pathlib.Path(args[args.index('--env-file') + 1])
                (root / 'offline-snapshot-env').write_text(env_file.read_text())
                (root / 'offline-snapshot-env-mode').write_text(oct(env_file.stat().st_mode & 0o777))
        if fixture.get('backup_fails'):
            print(json.dumps({'ok':False}))
            sys.exit(0)
        (root / 'backup-called').write_text('yes')
        fixture['backup_age'] = 0
        (root / 'fixture.json').write_text(json.dumps(fixture))
        print(json.dumps({'ok':True,'file':'new.tar.gz'}))
    elif args[:2] == ['system','df'] and 'cache_gb' in fixture:
        print(json.dumps({'Type':'Images','Size':'1.1GB','Reclaimable':'400MB (36%)'}))
        print(json.dumps({'Type':'Build Cache','Size':str(fixture['cache_gb']+2.1)+'GB','Reclaimable':str(fixture['cache_gb'])+'GB'}))
    elif 'statvfs' in args[-1]:
        print(json.dumps({'/data':fixture.get('disk_gib',20)*1024**3,'/backups':20*1024**3}))
    elif 'backup_dir' in args[-1]:
        hours = fixture.get('backup_age',1)
        print(json.dumps({'newest':None if hours is None else time.time()-hours*3600}))
    elif 'search_log_status' in args[-1]:
        if fixture.get('old_image'):
            print("No module named 'iho.diagnostics'",file=sys.stderr)
            sys.exit(1)
        print(json.dumps({'expired_rows':fixture.get('expired',0),'retention_days':183}))
    elif 'brain_access_status' in args[-1]:
        if fixture.get('old_image'):
            print("ImportError: cannot import name 'brain_access_status' from 'iho.diagnostics'",file=sys.stderr)
            sys.exit(1)
        print(json.dumps({'shared_brains':fixture.get('shared_brains',0),'group_members':0,'inactive_grants':0,'people_to_regrant':0}))
    else:
        sys.exit(1)
'''


class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='iho-doctor-test.')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for path in ('bin', '.iho', 'server', 'scripts'):
            (self.root / path).mkdir()
        shutil.copy2(SOURCE / 'install.sh', self.root / 'entry.sh')
        shutil.copy2(SOURCE / 'scripts/doctor.py', self.root / 'scripts/doctor.py')
        self.state()
        (self.root / '.iho/install.conf').write_text('HTTPS_MODE=local\nLOCAL_PORT=8080\nPUBLIC_URL=https://example.test\nBACKUP_DIR=/backups\n')
        (self.root / 'server/.env').write_text('IHO_OIDC_CLIENT_SECRET='+SECRET+'\nIHO_SEARCH_LOG_ENABLED=false\n')
        (self.root / '.iho/tunnel.env').write_text('TUNNEL_TOKEN=fake-tunnel-private-42\n')
        self.fixture = dict(checkout=OLD, secret=SECRET)
        self.save_fixture()
        for name in ('docker','curl','git','ps','openssl','install.sh'):
            path = self.root / 'bin' / name
            path.write_text(STUB)
            path.chmod(0o755)
        shutil.copy2(self.root / 'bin/install.sh', self.root / 'install.sh')
        self.env = dict(os.environ, PATH=str(self.root / 'bin')+os.pathsep+os.environ['PATH'], DOCTOR_FAKE_ROOT=str(self.root), PYTHONDONTWRITEBYTECODE='1')
        self.env.pop('IHO_STATE_DIR', None)
        self.env.pop('IHO_SERVER_ENV', None)

    def state(self, status='completed', commit=OLD):
        (self.root / '.iho/state.env').write_text(f"STATUS='{status}'\nINSTALLED_COMMIT='{commit}'\nFAILED_STAGE='server'\n")

    def save_fixture(self):
        (self.root / 'fixture.json').write_text(json.dumps(self.fixture))

    def invoke(self, *flags, json_output=True):
        self.save_fixture()
        args = ['bash', str(self.root / 'entry.sh'), 'doctor', *flags]
        if json_output:
            args.append('--json')
        proc = subprocess.run(args, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        # Assert booleans only: never expose the fake secret through assertion output.
        self.assertFalse(SECRET in proc.stdout or SECRET in proc.stderr, 'secret leaked')
        self.assertFalse('fake-tunnel-private-42' in proc.stdout or 'fake-tunnel-private-42' in proc.stderr, 'tunnel secret leaked')
        report = json.loads(proc.stdout) if json_output and proc.returncode != 2 else None
        if report:
            self.assertEqual(set(report['summary']),{'ok','warn','fail','fix_now','recommended','repaired'})
            for c in report['checks']:
                self.assertTrue({'name','status','detail','evidence'} <= c.keys())
                self.assertIn(c['status'],('ok','warn','fail'))
                self.assertTrue(all(isinstance(e,str) for e in c['evidence']))
                if 'repair' in c:
                    self.assertEqual(set(c['repair']),{'id','description','safe','command'})
                    self.assertIsInstance(c['repair']['safe'],bool)
                if 'repaired' in c:
                    self.assertEqual(set(c['repaired']),{'ok','detail','backup'})
                    self.assertIsInstance(c['repaired']['ok'],bool)
                    self.assertTrue(c['repaired']['backup'] is None or isinstance(c['repaired']['backup'],str))
            for status in ('ok','warn','fail'):
                self.assertEqual(report['summary'][status],sum(c['status']==status for c in report['checks']))
            self.assertEqual(report['summary']['repaired'],sum(c.get('repaired',{}).get('ok') is True for c in report['checks']))
        return proc, report

    def by_name(self, report, name):
        return next(c for c in report['checks'] if c['name'] == name)

    def hashes(self):
        return {str(p.relative_to(self.root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob('*') if p.is_file()}

    def calls(self):
        p = self.root / 'calls'
        return [json.loads(line) for line in p.read_text().splitlines()] if p.exists() else []

    def test_ahead_apply_once_and_snapshot(self):
        self.fixture['checkout'] = NEW
        proc, report = self.invoke()
        c = self.by_name(report,'running-commit')
        self.assertEqual(c['status'],'warn')
        self.assertEqual(c['repair']['id'],'apply-checkout')
        self.assertTrue(c['repair']['safe'])
        proc, report = self.invoke('--fix','--yes')
        c = self.by_name(report,'running-commit')
        self.assertEqual(proc.returncode,0)
        self.assertEqual(c['status'],'ok')
        self.assertTrue(c['repaired']['ok'])
        self.assertEqual(c['repaired']['backup'],'/backups/before-update.tar.gz')
        self.assertEqual(self.calls(),[['--apply','--no-pull','--yes','--non-interactive']])
        saved = list((self.root / '.iho/doctor-backups').glob('*/.iho/state.env'))
        self.assertEqual(len(saved),1)
        self.assertIn(OLD,saved[0].read_text())
        self.assertEqual(saved[0].parent.stat().st_mode & 0o777,0o700)

    def test_failed_install_repair(self):
        self.state('failed')
        proc, report = self.invoke()
        c = self.by_name(report,'install-state')
        self.assertEqual(proc.returncode,1)
        self.assertEqual(c['status'],'fail')
        self.assertIn('FAILED_STAGE=server',c['detail'])
        proc, report = self.invoke('--fix','--yes')
        self.assertEqual(proc.returncode,0)
        self.assertEqual(report['summary']['repaired'],1)
        self.assertEqual(self.calls(),[['--non-interactive','--yes']])
        self.assertIsNotNone(self.by_name(report,'install-state')['repaired']['backup'])

    def test_failed_and_ahead_deduplicate(self):
        self.state('failed')
        self.fixture['checkout'] = NEW
        _, report = self.invoke('--fix','--yes')
        self.assertEqual(len(self.calls()),1)
        self.assertEqual(report['summary']['repaired'],1)
        self.assertEqual(self.by_name(report,'running-commit')['status'],'ok')

    def test_report_and_lint_do_not_write(self):
        self.fixture['checkout'] = NEW
        self.save_fixture()
        before = self.hashes()
        proc, _ = self.invoke(json_output=False)
        self.assertEqual(proc.stdout,'')
        self.assertEqual(before,self.hashes())
        _, report = self.invoke('--lint')
        self.assertEqual(report['mode'],'lint')
        self.assertEqual(before,self.hashes())

    def test_unattended_fix_applies_nothing(self):
        self.state('failed')
        self.save_fixture()
        before = self.hashes()
        proc, report = self.invoke('--fix')
        self.assertEqual(proc.returncode,1)
        self.assertIn('applies nothing',proc.stderr)
        self.assertEqual(report['summary']['repaired'],0)
        self.assertEqual(before,self.hashes())

    def test_redaction_json_and_human(self):
        self.fixture['inspect_error'] = True
        proc, report = self.invoke('--verbose')
        self.assertIn('[redacted]',proc.stdout)
        self.assertIn('[redacted]',proc.stderr)
        self.assertTrue(any('[redacted]' in e for e in self.by_name(report,'server-container')['evidence']))
        proc, _ = self.invoke('--verbose',json_output=False)
        self.assertIn('[redacted]',proc.stderr)

    def test_contract_and_usage_exit_codes(self):
        proc, report = self.invoke()
        self.assertEqual(proc.returncode,0)
        self.assertEqual(set(report),{'doctor_version','product','mode','generated_at','install_dir','commit','duration_seconds','checks','summary','not_applicable'})
        self.assertEqual(report['doctor_version'],2)
        self.assertEqual(report['product'],'iho')
        # the commit looks like a token but is never redacted (LAB-112, seen on a hosted instance)
        self.assertEqual(report['commit'],self.fixture['checkout'])
        self.assertEqual(set(report['summary']),{'ok','warn','fail','fix_now','recommended','repaired'})
        for c in report['checks']:
            self.assertTrue({'name','status','detail','evidence'} <= c.keys())
            self.assertTrue(c.keys() <= {'name','status','detail','evidence','action','runbook','repair','repaired'})
            if c['status'] == 'ok':
                self.assertFalse('action' in c or 'runbook' in c)
            else:
                self.assertTrue({'action','runbook'} <= c.keys())
            if 'repair' in c:
                self.assertEqual(set(c['repair']),{'id','description','safe','command'})
        for c in report['not_applicable']:
            self.assertEqual(set(c),{'name','reason'})
        self.assertLess(proc.stderr.index('==> Fix now'),proc.stderr.index('==> Recommended'))
        self.assertLess(proc.stderr.index('==> Recommended'),proc.stderr.index('==> Repaired'))
        self.fixture['http'] = 503
        proc, report = self.invoke('--fix','--yes')
        self.assertEqual(proc.returncode,1)
        self.assertEqual(report['summary']['fix_now'],report['summary']['fail'])
        self.assertEqual(report['summary']['recommended'],report['summary']['warn'])
        proc, _ = self.invoke('--fix','--lint')
        self.assertEqual(proc.returncode,2)
        self.assertEqual(proc.stdout,'')
        proc, _ = self.invoke('--bogus')
        self.assertEqual(proc.returncode,2)

    def test_dirty_checkout_is_not_auto_applied(self):
        self.fixture['dirty'] = ' M tracked.py'
        _, report = self.invoke('--fix','--yes')
        c = self.by_name(report,'running-commit')
        self.assertEqual(c['status'],'warn')
        self.assertFalse(c['repair']['safe'])
        self.assertEqual(self.calls(),[])

    def test_interrupted_and_active_installer(self):
        self.state('running')
        _, report = self.invoke()
        self.assertEqual(self.by_name(report,'install-state')['status'],'fail')
        self.fixture['active'] = True
        _, report = self.invoke()
        self.assertEqual(self.by_name(report,'install-state')['status'],'warn')
        self.assertNotIn('repair',self.by_name(report,'install-state'))

    def test_backup_and_optional_modules(self):
        (self.root / 'server/.env').write_text('IHO_SEARCH_LOG_ENABLED=true\n')
        self.fixture.update(backup_age=80,expired=2)
        _, report = self.invoke()
        self.assertEqual(self.by_name(report,'backup-age')['status'],'fail')
        self.assertNotIn('repair',self.by_name(report,'search-log'))
        _, report = self.invoke('--fix','--yes')
        self.assertTrue(self.by_name(report,'backup-age')['repaired']['ok'])
        self.assertIsNone(self.by_name(report,'backup-age')['repaired']['backup'])

    def test_thresholds_and_failed_repair(self):
        self.fixture.update(disk_gib=1,backup_age=40,health='unhealthy',repair_failure=True)
        proc, report = self.invoke('--fix','--yes')
        self.assertEqual(proc.returncode,1)
        self.assertEqual(self.by_name(report,'disk')['status'],'fail')
        self.assertEqual(self.by_name(report,'server-container')['status'],'fail')
        self.assertFalse(self.by_name(report,'server-container')['repaired']['ok'])
        self.assertEqual(len(self.calls()),1)

    def test_https_and_disk_thresholds(self):
        conf = self.root / '.iho/install.conf'
        conf.write_text(conf.read_text().replace('HTTPS_MODE=local','HTTPS_MODE=caddy\nCADDY_TLS=acme\nIHO_HOSTNAME=example.test'))
        self.fixture.update(cert_days=7,disk_gib=9)
        _, report = self.invoke()
        self.assertEqual(self.by_name(report,'https')['status'],'warn')
        self.assertEqual(self.by_name(report,'disk')['status'],'warn')
        self.fixture.update(cert_days=-1,disk_gib=1)
        _, report = self.invoke()
        self.assertEqual(self.by_name(report,'https')['status'],'fail')
        self.assertEqual(self.by_name(report,'disk')['status'],'fail')
        conf.write_text(conf.read_text().replace('HTTPS_MODE=caddy','HTTPS_MODE=tunnel'))
        _, report = self.invoke()
        self.assertEqual(self.by_name(report,'https')['status'],'ok')

    def test_no_state_no_automatic_install(self):
        (self.root / '.iho/state.env').unlink()
        _, report = self.invoke('--fix','--yes')
        c = self.by_name(report,'install-state')
        self.assertEqual(c['status'],'fail')
        self.assertNotIn('repair',c)
        self.assertEqual(self.calls(),[])

    def test_memory_thresholds_and_missing_docker(self):
        spec = importlib.util.spec_from_file_location('doctor', SOURCE / 'scripts/doctor.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        args = type('Args',(),dict(root=self.root,state_dir=self.root/'.iho',server_env=self.root/'server/.env',answers=self.root/'.iho/install.conf'))()
        with patch.dict(os.environ,self.env):
            doctor = module.Doctor(args)
        with patch.object(module.sys,'platform','linux'), patch.object(Path,'read_text',return_value='MemTotal: 1000 kB\nMemAvailable: 20 kB\n'):
            self.assertEqual(doctor.memory()['status'],'fail')
        with patch.object(module.sys,'platform','linux'), patch.object(Path,'read_text',return_value='MemTotal: 1000 kB\nMemAvailable: 90 kB\n'):
            self.assertEqual(doctor.memory()['status'],'warn')
        with patch.object(module.shutil,'which',return_value=None):
            self.assertEqual(doctor.server_container()['status'],'fail')
            self.assertEqual(doctor.disk(),'Docker missing')

    def test_build_cache_is_reported_and_pruned(self):
        # Dry Run (t4g.small, 20 GiB): 9.4 GB of build cache, 7.3 GB reclaimable, stopped an update.
        self.fixture['cache_gb'] = 7.3
        proc, report = self.invoke()
        c = self.by_name(report,'disk')
        self.assertEqual(proc.returncode,0)
        self.assertEqual(c['status'],'warn')
        self.assertIn('7.3 GB of Docker build cache can be pruned',c['detail'])
        self.assertIn('build cache: 9.4 GB, 7.3 GB reclaimable',c['evidence'])
        self.assertEqual(c['repair'],dict(id='prune-build-cache',safe=True,command='./install.sh prune',description=c['repair']['description']))
        self.assertEqual(c['action'],'./install.sh prune')
        before = self.hashes()
        self.invoke('--lint')
        self.assertEqual(self.calls(),[])
        proc, report = self.invoke('--fix','--yes')
        c = self.by_name(report,'disk')
        self.assertEqual(proc.returncode,0)
        self.assertEqual(self.calls(),[['prune']])
        self.assertEqual(c['status'],'ok')
        self.assertTrue(c['repaired']['ok'])
        self.assertIsNone(c['repaired']['backup'])
        self.assertFalse((self.root / '.iho/doctor-backups').exists())
        self.assertEqual({k:v for k,v in self.hashes().items() if k not in ('calls','fixture.json')},
                         {k:v for k,v in before.items() if k != 'fixture.json'})

    def test_small_build_cache_needs_no_prune(self):
        self.fixture['cache_gb'] = 0.5
        _, report = self.invoke()
        c = self.by_name(report,'disk')
        self.assertEqual(c['status'],'ok')
        self.assertNotIn('repair',c)
        self.assertIn('build cache: 2.6 GB, 0.5 GB reclaimable',c['evidence'])

    def test_low_docker_disk_and_sizes(self):
        spec = importlib.util.spec_from_file_location('doctor', SOURCE / 'scripts/doctor.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.docker_size('7.312GB'),7312000000)
        self.assertEqual(module.docker_size('400MB (36%)'),400000000)
        self.assertEqual(module.docker_size('0B'),0)
        self.assertIsNone(module.docker_size('n/a'))
        args = type('Args',(),dict(root=self.root,state_dir=self.root/'.iho',server_env=self.root/'server/.env',answers=self.root/'.iho/install.conf'))()
        with patch.dict(os.environ,self.env):
            doctor = module.Doctor(args)
            usage = type('Usage',(),dict(free=4 * 1024 ** 3))()
            real_run = module.run
            fake = lambda a, **k: (0, '/var/lib/docker', '') if a[:2] == ['docker','info'] else real_run(a, **k)
            with patch.object(module,'run',fake), patch.object(module.shutil,'disk_usage',return_value=usage):
                c = doctor.disk()
        self.assertEqual(c['status'],'warn')
        self.assertIn('4.0 GiB free for Docker; an update needs 5 GiB',c['detail'])
        self.assertNotIn('repair',c)
        self.assertIn('copy-backups',c['action'])

    def test_old_image_diagnostics_are_not_applicable(self):
        (self.root / 'server/.env').write_text('IHO_SEARCH_LOG_ENABLED=true\n')
        self.fixture['old_image'] = True
        proc, report = self.invoke()
        self.assertEqual(proc.returncode,0)
        names = {c['name'] for c in report['not_applicable']}
        self.assertTrue({'search-log','brain-access'} <= names)

    def test_brain_access_leftovers_warn(self):
        _, report = self.invoke()
        self.assertEqual(self.by_name(report,'brain-access')['status'],'ok')
        self.fixture['shared_brains'] = 2
        proc, report = self.invoke()
        c = self.by_name(report,'brain-access')
        self.assertEqual((proc.returncode,c['status']),(0,'warn'))
        self.assertIn('shared_brains=2',c['evidence'])
        self.assertNotIn('repair',c)
        self.assertIn('brain_grant',c['action'])

    def test_apply_snapshot_failure_preserves_configuration(self):
        self.fixture.update(checkout=NEW,backup_fails=True)
        self.save_fixture()
        conf = self.root / '.iho/install.conf'
        conf.write_text(conf.read_text()+'AUTH_PROVIDER=iht\nADMIN_EMAILS=ana@example.test\n')
        paths = [conf,self.root/'.iho/state.env',self.root/'server/.env']
        before = {p:p.read_bytes() for p in paths}
        proc = subprocess.run(['bash',str(self.root/'entry.sh'),'--apply','--no-pull','--yes','--non-interactive'],
                              env=self.env,stdin=subprocess.DEVNULL,capture_output=True,text=True)
        self.assertFalse(SECRET in proc.stdout or SECRET in proc.stderr,'secret leaked')
        self.assertEqual(proc.returncode,1)
        self.assertIn('snapshot before the update failed',proc.stderr)
        self.assertTrue({p:p.read_bytes() for p in paths} == before,'configuration changed before successful snapshot')

    def test_apply_stopped_server_takes_offline_snapshot(self):
        self.fixture.update(checkout=NEW,running=False)
        self.save_fixture()
        conf = self.root / '.iho/install.conf'
        conf.write_text(conf.read_text()+'AUTH_PROVIDER=iht\nADMIN_EMAILS=ana@example.test\n')
        server_env = self.root/'server/.env'
        server_env.write_text(server_env.read_text()+"IHO_AUTH_MODE='standalone'\n")  # as env_set writes values
        proc = subprocess.run(['bash',str(self.root/'entry.sh'),'--apply','--no-pull','--yes','--non-interactive'],
                              env=self.env,stdin=subprocess.DEVNULL,capture_output=True,text=True)
        self.assertFalse(SECRET in proc.stdout or SECRET in proc.stderr,'secret leaked')
        # Subsequent preflight fails with our minimal Docker stub; snapshot must precede it.
        self.assertIn('snapshot taken: /backups/new.tar.gz',proc.stderr)
        argv = json.loads((self.root/'offline-snapshot').read_text())
        # docker run keeps quotes as part of a value: the snapshot gets a plain 0600 copy of server/.env, removed after
        env_copy = argv[argv.index('--env-file')+1]
        self.assertNotEqual(env_copy,str(self.root/'server/.env'))
        self.assertEqual(argv[:5]+argv[6:],['run','--rm','--volumes-from','iho','--env-file','iho-server:'+OLD[:12],'iho','backup-now'])
        self.assertFalse(os.path.exists(env_copy),'the plain copy of server/.env was left behind')
        self.assertEqual((self.root/'offline-snapshot-env-mode').read_text(),'0o600')
        plain = (self.root/'offline-snapshot-env').read_text()
        self.assertNotIn("='",plain)
        self.assertIn('IHO_AUTH_MODE=standalone\n',plain)


unittest.main(verbosity=2)
PY
