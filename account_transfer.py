"""Authenticated account transfer jobs. Archives are password encrypted in helpers.

Production is never touched on import preview. Restored accounts remain held until
an explicit activation after source shutdown. No password is written to job files.
"""
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
import traceback
import sys
import uuid

from account_identity import valid_slug, valid_owner
from retention import read_json, write_json

ROOT = Path(__file__).resolve().parent
CHUNK = 262144
MAX_PACKAGE = 8 * 1024**3 + 128


def password_ok(value):
    if not isinstance(value, str) or not 12 <= len(value.encode()) <= 1024:
        raise ValueError('transfer_password_length')


def compatibility(old, new):
    changes = {k: {'before': old.get(k), 'after': new.get(k)}
               for k in old.keys() | new.keys() if old.get(k) != new.get(k)}
    allowed = {'architecture', 'worker_sha256', 'browser_sha256', 'os_release_sha256'}
    if set(changes) - allowed:
        raise ValueError('transfer_locale_change_rejected')
    if old.get('architecture') not in ('aarch64', 'x86_64') or new.get('architecture') not in ('aarch64', 'x86_64'):
        raise ValueError('transfer_architecture_unsupported')
    return changes


class Transfers:
    def __init__(self, broker, cli):
        self.broker, self.cli = broker, cli
        self.root = broker.folder/'transfers'
        self.root.mkdir(mode=0o700, exist_ok=True)
        self.lock = threading.RLock()
        self.import_lock = threading.Lock()
        self.operations = {}
        # Holds survive controller restarts. Never silently restart an exported account.
        for p in self.root.glob('hold-*.json'):
            owner = read_json(p)['owner']
            if not valid_owner(owner):
                raise ValueError('transfer_hold_invalid')
            broker.gate.blocked.add(owner)
        for p in self.root.glob('*/job.json'):
            job = read_json(p)
            if job['phase']=='uploading':
                path=p.parent/'account.cpat'
                if path.exists() and path.stat().st_size<=job['bytes']:
                    job['received']=path.stat().st_size
                    write_json(p,job)
            if job['phase'] in ('draining', 'exporting', 'inspecting', 'restoring', 'activating', 'discarding'):
                job.update(phase='interrupted', error='transfer_interrupted_review_required')
                write_json(p, job)

    def folder(self, ident):
        if not isinstance(ident, str) or not re.fullmatch('[0-9a-f]{32}', ident):
            raise ValueError('transfer_id_invalid')
        return self.root/ident

    def load(self, ident):
        return read_json(self.folder(ident)/'job.json')

    def save(self, job, **values):
        with self.lock:
            job.update(values, updated_at=int(time.time()))
            write_json(self.folder(job['id'])/'job.json', job)

    def public(self, job):
        keys = ('id', 'kind', 'phase', 'slug', 'bytes', 'received', 'sha256', 'error',
                'mode', 'created_at', 'updated_at', 'preview', 'runtime_changes')
        value={k: job[k] for k in keys if k in job}
        if valid_slug(job.get('slug')):
            hold=self.root/('hold-'+job['slug'].upper()+'.json')
            value['held']=hold.exists() and read_json(hold).get('job')==job['id']
        return value

    def new(self, kind, **values):
        ident = uuid.uuid4().hex
        self.folder(ident).mkdir(mode=0o700)
        job = dict(id=ident, kind=kind, phase='created', created_at=int(time.time()))
        job.update(values)
        self.save(job)
        return job

    def run(self, args, **kwargs):
        return subprocess.run(self.cli+args, check=True, stderr=subprocess.PIPE, **kwargs)

    def output(self, args):
        return self.run(args, stdout=subprocess.PIPE, text=True).stdout.strip()

    def helper(self, image, mounts):
        args = ['run', '--rm', '-i', '--pull=never', '--network', 'none', '--read-only',
                '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
                '--memory', '512m', '--pids-limit', '64', '--user', '0:0',
                '--cap-add', 'CHOWN', '--cap-add', 'DAC_OVERRIDE']
        for volume, path, readonly in mounts:
            args += ['--mount', 'type=volume,source='+volume+',target='+path+(',readonly' if readonly else '')]
        return args + ['--entrypoint', 'python3', image, '-B', '-c']

    def start(self, job, fn, *args):
        def task():
            try:
                fn(job, *args)
            except Exception as error:
                frames=[{'file':Path(f.filename).name,'line':f.lineno,'function':f.name} for f in traceback.extract_tb(error.__traceback__)]
                print(json.dumps({'transfer_job':job['id'],'exception_type':type(error).__name__,'frames':frames}),file=sys.stderr,flush=True)
                code = str(error)
                if not isinstance(error, ValueError) or not re.fullmatch('transfer_[a-z_]+', code):
                    code = 'transfer_failed_review_required'
                self.save(job, phase='failed', error=code)
            finally:
                with self.lock:
                    self.operations.pop(job['id'], None)
        with self.lock:
            if job['id'] in self.operations:
                raise ValueError('transfer_operation_running')
            thread = threading.Thread(target=task, daemon=True)
            self.operations[job['id']] = thread
            thread.start()
        return self.public(job)

    def hold(self, owner, job):
        with self.broker.gate.lock:
            if owner in self.broker.gate.blocked:
                raise ValueError('transfer_account_already_held')
            write_json(self.root/('hold-'+owner+'.json'), {'owner': owner, 'job': job['id']})
            self.broker.gate.blocked.add(owner)

    def release(self, owner):
        with self.broker.gate.lock:
            (self.root/('hold-'+owner+'.json')).unlink()
            self.broker.gate.blocked.discard(owner)

    def export(self, job, password):
        b, owner = self.broker, job['slug'].upper()
        self.hold(owner, job)
        self.save(job, phase='draining')
        # No one-hour request timeout: gate refuses new work and lets existing work finish.
        while b.gate.status(owner)['admitted_requests']:
            if b.stopping.wait(.2):
                raise ValueError('transfer_controller_stopping')
        with b.protection.lock_for(owner):
            card = b.protection.control.load(owner)
            info = b.protection.control.inspect(card)
            if info['State']['Running']:
                while True:
                    state = b.invoke(owner, '/health', {})[1]
                    if state.get('authorization_pending'):
                        raise ValueError('transfer_authorization_pending')
                    if not any(state.get(k) for k in ('active_calls', 'refreshing', 'account_updating')):
                        break
                    if b.stopping.wait(.2):
                        raise ValueError('transfer_controller_stopping')
                b.protection.browser_closed(card)
                self.output(['stop', '-t', '60', card['container']])
            self.save(job, phase='exporting')
            # Keep the helper and account disk checks separate: Colima storage may
            # be full even when the Mac filesystem has room for the encrypted file.
            metadata = self.metadata(owner, card)
            script = (ROOT/'image/account_transfer_archive.py').read_text()
            mounts = [(card['volume'], '/state', True), (card['backup'], '/backup', True),
                      (card['network_config'], '/network-config', True)]
            path = self.folder(job['id'])/'account.cpat.pending'
            options = json.dumps(dict(action='pack', password=password, metadata=metadata)).encode()+b'\n'
            with path.open('xb') as out:
                path.chmod(0o600)
                self.run(self.helper(card['image'], mounts)+[script], input=options, stdout=out)
                out.flush(); os.fsync(out.fileno())
            final = path.with_suffix('')
            os.replace(path, final)
            self.save(job, bytes=final.stat().st_size, sha256=file_hash(final))
            if job['mode'] == 'backup' and info['State']['Running']:
                b.protection.control.start(owner)
                b.protection.control.wait_started(card)
            if job['mode'] == 'backup':
                self.release(owner)
            self.save(job, phase='complete')

    def metadata(self, owner, card):
        b, slug = self.broker, owner.lower()
        with b.connect() as db:
            db.row_factory = __import__('sqlite3').Row
            attempts = [dict(r) for r in db.execute('SELECT * FROM attempts WHERE owner=?', (owner,))]
        floor = b.folder/('credential-floor-'+owner+'.json')
        return dict(schema=1, account=b.registry.get(slug), card=card,
                    identity=b.metadata.identity(slug), route=b.metadata.route(slug),
                    protection=b.protection.state(owner), attempts=attempts,
                    credential_floor=read_json(floor) if floor.exists() else {'revision': 0},
                    excludes=['host-global-api-keys', 'other-accounts', 'host-aggregate-resource-history',
                              'host-derived-sample-exports', 'older-host-backup-packages'], source_stopped=True)

    def inspect_import(self, job, password):
        self.save(job, phase='inspecting')
        stage = 'cpa-transfer-'+job['id']
        self.save(job, staging_volume=stage)
        self.output(['volume', 'create', '--label', 'cpa.transfer='+job['id'], stage])
        command = self.helper(self.broker.protection.control.image, [(stage, '/transfer', False)])
        script = (ROOT/'image/account_transfer_archive.py').read_text()
        process = subprocess.Popen(self.cli+command+[script], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            process.stdin.write(json.dumps(dict(action='unpack', password=password)).encode()+b'\n')
            with (self.folder(job['id'])/'account.cpat').open('rb') as src:
                shutil.copyfileobj(src, process.stdin, 1024*1024)
            process.stdin.close()
            raw = process.stdout.read()
            if process.wait() != 0:
                raise ValueError('transfer_password_or_archive_invalid')
            metadata = json.loads(raw)
        finally:
            if process.poll() is None:
                process.kill(); process.wait()
            for f in (process.stdin, process.stdout, process.stderr):
                f.close()
        self.validate_metadata(metadata)
        write_json(self.folder(job['id'])/'metadata.json', metadata)
        card = metadata['card']
        runtime = json.loads(self.output(['run', '--rm', '--pull=never', '--network', 'none',
                     '-e', 'NETWORK_STAGE=maintenance', '-e', 'TZ='+card['runtime']['timezone'],
                     '--entrypoint', 'python3', self.broker.protection.control.image, '-B', '/opt/native/retention_cli.py', 'inventory']))
        changes = compatibility(card['runtime'], runtime)
        self.save(job, phase='preview', slug=metadata['account']['slug'], runtime=runtime,
                  runtime_changes=changes, preview={'account': metadata['account']['label'],
                  'environment_id': card['environment_id'], 'source_arch': card['runtime']['architecture'],
                  'target_arch': runtime['architecture'], 'bytes': job['bytes'],
                  'excludes': metadata['excludes'], 'activation': 'manual_after_source_stopped'})

    def validate_metadata(self, m):
        b = self.broker
        if m.get('schema') != 1 or m.get('source_stopped') is not True:
            raise ValueError('transfer_metadata_invalid')
        a, card = m['account'], m['card']
        b.registry.validate(a['slug'], a['label'], a['provider'])
        if not valid_owner(a['owner']) or a['owner'] != a['slug'].upper() or card['owner'] != a['owner']:
            raise ValueError('transfer_account_binding_invalid')
        uuid.UUID(card['environment_id'])
        if card.get('account_definition') != {k:a[k] for k in ('slug','owner','provider')}:
            raise ValueError('transfer_account_binding_invalid')
        if not re.fullmatch('[a-z0-9-]{1,100}', m['protection'].get('snapshot','')):
            raise ValueError('transfer_snapshot_invalid')
        if type(m['credential_floor'].get('revision')) is not int or m['credential_floor']['revision']<0:
            raise ValueError('transfer_revision_invalid')
        if a['provider'] not in b.available_providers():
            raise ValueError('transfer_provider_mode_mismatch')
        if any(r['slug'] == a['slug'] for r in b.registry.list()):
            raise ValueError('transfer_duplicate_account')
        if m.get('identity') and any(v.get('key') == m['identity']['key'] for v in b.metadata.read()['identities'].values()):
            raise ValueError('transfer_duplicate_account')
        for path in b.protection.control.folder.glob('*.json'):
            if read_json(path).get('environment_id') == card['environment_id']:
                raise ValueError('transfer_duplicate_environment')
        if any(row.get('owner') != a['owner'] for row in m['attempts']):
            raise ValueError('transfer_foreign_history')

    def restore(self, job):
        b = self.broker
        with self.import_lock:
            m = read_json(self.folder(job['id'])/'metadata.json')
            self.validate_metadata(m)
            self.save(job, phase='restoring')
            old, new = m['card'], copy.deepcopy(m['card'])
            new.update(image=b.protection.control.image, runtime=job['runtime'], network=b.protection.control.fixture['network'],
                       security_policy_sha256=b.protection.control.seccomp_sha256)
            prefix = 'account-import-'+job['id']
            mounts = [(job['staging_volume'], '/transfer', True)]
            for field, target in [('volume', '/state'), ('backup', '/backup'), ('network_config', '/network-config')]:
                new[field] = prefix+'-'+field
            # Journal names before the first allocation, so interruption cannot hide volumes.
            new.pop('container',None)
            self.save(job, new_card=new)
            for field, target in [('volume', '/state'), ('backup', '/backup'), ('network_config', '/network-config')]:
                self.output(['volume', 'create', '--label', 'cpa.retention.id='+old['environment_id'], '--label','cpa.transfer='+job['id'], new[field]])
                mounts.append((new[field], target, False))
            self.save(job, new_card=new)
            script = (ROOT/'image/account_transfer_restore.py').read_text()
            proof = json.loads(self.run(self.helper(b.protection.control.image, mounts)+[script],
                        input=json.dumps({'old': old, 'new': new, 'snapshot': m['protection']['snapshot']}).encode(),
                        stdout=subprocess.PIPE).stdout)
            # Register only after validated volume restoration. Keep a durable hold before publishing.
            self.hold(new['owner'], job)
            b.registry.register(m['account']['slug'], m['account']['label'], m['account']['provider'])
            new['container'] = self.output(['create', '--label','cpa.transfer='+job['id'], *b.protection.control.args(new, runtime=True), b.protection.control.image])
            self.save(job, new_card=new)
            write_json(b.protection.control.card(new['owner']), new)
            protection = dict(m['protection'], phase='imported_stopped', manifest_sha256=proof['manifest_sha256'],
                              browser_closed=True, imported_at=int(time.time()), runtime_changes=job['runtime_changes'])
            write_json(b.protection.record(new['owner']), protection)
            if m.get('identity'):
                b.metadata.bind(new['owner'].lower(), m['identity'])
            route = {k: v for k, v in m['route'].items() if k in ('priority', 'weight', 'disabled')}
            route['disabled'] = True
            b.metadata.patch_route(new['owner'].lower(), route)
            write_json(b.folder/('credential-floor-'+new['owner']+'.json'), m['credential_floor'])
            with b.connect() as db:
                db.execute('INSERT INTO bindings VALUES(?,?)', (new['owner'], new['container']))
                columns = {r[1] for r in db.execute('PRAGMA table_info(attempts)')}
                for attempt in m['attempts']:
                    row = {k: v for k, v in attempt.items() if k in columns}
                    row['id'] = job['id']+'-'+row['id']
                    keys = sorted(row)
                    db.execute('INSERT INTO attempts ('+','.join(keys)+') VALUES ('+','.join('?' for _ in keys)+')', [row[k] for k in keys])
            self.save(job, phase='imported_stopped', proof=proof)

    def discard_import(self, job):
        """Remove only this unactivated import's labeled resources; safe to retry."""
        b=self.broker
        with self.import_lock:
            new=job.get('new_card'); containers=[]; volumes=[]
            for ident in self.output(['ps','-aq','--no-trunc','--filter','label=cpa.transfer='+job['id']]).splitlines():
                item=json.loads(self.output(['inspect',ident]))[0]
                if item['State']['Running'] or item['Config']['Labels'].get('cpa.transfer')!=job['id']:
                    raise ValueError('transfer_cannot_discard_running')
                containers.append(ident)
            for name in self.output(['volume','ls','-q','--filter','label=cpa.transfer='+job['id']]).splitlines():
                info=json.loads(self.output(['volume','inspect',name]))[0]
                if (info.get('Labels') or {}).get('cpa.transfer')!=job['id']:
                    raise ValueError('transfer_volume_binding_invalid')
                volumes.append(name)
            if new:
                owner,slug=new['owner'],new['owner'].lower()
                hold=self.root/('hold-'+owner+'.json')
                if hold.exists() and read_json(hold).get('job')!=job['id']:
                    raise ValueError('transfer_account_binding_invalid')
                card=b.protection.control.folder/(owner+'.json')
                if card.exists():
                    current=read_json(card)
                    if current.get('environment_id')!=new['environment_id'] or current.get('volume')!=new['volume']:
                        raise ValueError('transfer_account_binding_invalid')
                    if current.get('container') and current['container'] not in containers:
                        if current['container']!=new.get('container') or current['container'] in self.output(['ps','-aq','--no-trunc']).splitlines():
                            raise ValueError('transfer_account_binding_invalid')
                if any(row['slug']==slug for row in b.registry.list()) and not hold.exists():
                    raise ValueError('transfer_hold_missing')
            # All checks precede mutations. Labelled containers are stopped;
            # docker volume rm also refuses volumes in use by another container.
            for ident in containers:self.output(['rm',ident])
            for name in volumes:self.output(['volume','rm',name])
            if new:
                with b.connect() as db:
                    db.execute('DELETE FROM bindings WHERE owner=? AND container=?',(owner,new.get('container','')))
                    db.execute('DELETE FROM attempts WHERE owner=? AND id LIKE ?',(owner,job['id']+'-%'))
                card.unlink(missing_ok=True)
                b.protection.record(owner).unlink(missing_ok=True)
                (b.folder/('credential-floor-'+owner+'.json')).unlink(missing_ok=True)
                with b.metadata.lock:
                    metadata=b.metadata.read()
                    for key in ('identities','routes'):metadata[key].pop(slug,None)
                    write_json(b.metadata.path,metadata)
                with b.registry.lock:
                    accounts=b.registry.read();accounts['accounts']=[r for r in accounts['accounts'] if r['slug']!=slug]
                    write_json(b.registry.path,accounts)
                if hold.exists():self.release(owner)
            self.save(job,phase='discarded',error=None)
            # Retain the encrypted uploaded package and the task receipt; never
            # delete the user's only archive during recovery cleanup.

    def activate(self, job):
        previous_phase = job['phase']
        self.save(job, phase='activating', error=None)
        b, owner = self.broker, job['slug'].upper()
        card = b.protection.control.load(owner)
        try:
            b.protection.control.start(owner)
            b.protection.control.wait_started(card)
        except Exception as error:
            # A failed readiness check must not leave a background worker running.
            # Retain the durable dispatch hold and let the user retry activation.
            self.run(['stop', '-t', '15', card['container']], stdout=subprocess.DEVNULL, timeout=30)
            if b.protection.control.inspect(card)['State']['Running']:
                raise ValueError('transfer_activation_cleanup_failed') from None
            from creation_progress import CreationFailure
            code = 'transfer_'+error.code if isinstance(error, CreationFailure) else 'transfer_activation_failed'
            self.save(job, phase='imported_stopped' if job['kind']=='import' else previous_phase,
                      error=code, last_activation_failed_at=int(time.time()))
            return
        b.protection.phase(owner, 'ready')
        if job['kind'] == 'import':
            m = read_json(self.folder(job['id'])/'metadata.json')
            b.metadata.patch_route(job['slug'], {'disabled': bool(m['route'].get('disabled', False))})
        self.release(owner)
        self.save(job, phase='activated')

    def action(self, body):
        op = body.get('action')
        with self.lock:
            if op == 'transfer-export':
                if not valid_slug(body.get('slug')) or body.get('mode') not in ('backup', 'migration'):
                    raise ValueError('transfer_request_invalid')
                password_ok(body.get('password'))
                self.broker.registry.get(body['slug'])
                job = self.new('export', slug=body['slug'], mode=body['mode'])
                return 202, self.start(job, self.export, body['password'])
            if op == 'transfer-upload':
                size = body.get('bytes')
                if type(size) is not int or not 0 < size <= MAX_PACKAGE:
                    raise ValueError('transfer_size_limit')
                if shutil.disk_usage(self.root).free < size*2 + 64*1024**2:
                    raise ValueError('transfer_disk_space')
                job = self.new('import', phase='uploading', bytes=size, received=0)
                (self.folder(job['id'])/'account.cpat').touch(mode=0o600)
                return 201, self.public(job)
            job = self.load(body.get('id'))
            if op == 'transfer-status':
                return 200, self.public(job)
            if op == 'transfer-upload-chunk':
                block = base64.b64decode(body.get('data', ''), validate=True)
                offset=body.get('offset')
                if job['phase']!='uploading' or type(offset) is not int or offset<0 or not 0<len(block)<=CHUNK or offset+len(block)>job['bytes']:
                    raise ValueError('transfer_chunk_invalid')
                if offset<job['received']:
                    with (self.folder(job['id'])/'account.cpat').open('rb') as f:
                        f.seek(offset)
                        if offset+len(block)<=job['received'] and f.read(len(block))==block:
                            return 200,self.public(job)
                    raise ValueError('transfer_chunk_invalid')
                if offset!=job['received'] or (self.folder(job['id'])/'account.cpat').stat().st_size!=offset:
                    raise ValueError('transfer_chunk_invalid')
                with (self.folder(job['id'])/'account.cpat').open('ab') as f:
                    f.write(block); f.flush(); os.fsync(f.fileno())
                self.save(job, received=job['received']+len(block))
                return 200, self.public(job)
            if op == 'transfer-inspect':
                password_ok(body.get('password'))
                if job['phase'] != 'uploading' or job['received'] != job['bytes']:
                    raise ValueError('transfer_upload_incomplete')
                return 202, self.start(job, self.inspect_import, body['password'])
            if op == 'transfer-download':
                if job['kind'] != 'export' or job['phase'] != 'complete':
                    raise ValueError('transfer_not_downloadable')
                offset = body.get('offset')
                if type(offset) is not int or not 0 <= offset <= job['bytes']:
                    raise ValueError('transfer_offset_invalid')
                with (self.folder(job['id'])/'account.cpat').open('rb') as f:
                    f.seek(offset); data = f.read(CHUNK)
                return 200, {'data': base64.b64encode(data).decode(), 'offset': offset, 'eof': offset+len(data) == job['bytes']}
            if op == 'transfer-restore':
                if job['phase'] != 'preview' or body.get('confirm_runtime_changes') is not True:
                    raise ValueError('transfer_preview_confirmation_required')
                return 202, self.start(job, self.restore)
            if op == 'transfer-activate':
                permitted=job['phase'] in ('imported_stopped','complete') or (job['kind']=='export' and job['phase'] in ('failed','interrupted'))
                if not permitted or body.get('other_host_stopped') is not True or job['id'] in self.operations:
                    raise ValueError('transfer_source_stop_confirmation_required')
                if not (self.root/('hold-'+job['slug'].upper()+'.json')).exists():
                    raise ValueError('transfer_hold_missing')
                return 202, self.start(job, self.activate)
            if op=='transfer-discard':
                if job['kind']!='import' or job['phase'] not in ('uploading','preview','failed','interrupted') or job['id'] in self.operations:
                    raise ValueError('transfer_cannot_discard')
                self.save(job,phase='discarding',error=None)
                return 202,self.start(job,self.discard_import)
            raise ValueError('transfer_action_invalid')


def file_hash(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()
