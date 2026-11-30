"""Restore authenticated quarantine into NEW offline volumes. Never start a worker."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0, '/opt/native')
from retention import binding, digest, read_json, write_json
from bundle_io import SnapshotReader


def restore(spec, stage=Path('/transfer/verified'), targets=None):
    targets = targets or {'state': Path('/state'), 'backup': Path('/backup'), 'network': Path('/network-config')}
    old, new = spec['old'], spec['new']
    for k in ('owner', 'environment_id', 'network_config_sha256', 'account_definition'):
        if old[k] != new[k]:
            raise ValueError('transfer_identity_changed')
    expected = binding(old['owner'], old['environment_id'], old['runtime'])
    updated = binding(new['owner'], new['environment_id'], new['runtime'])
    if read_json(stage/'state/retention.json') != expected:
        raise ValueError('transfer_environment_binding_invalid')
    changes = {k for k in old['runtime'].keys() | new['runtime'].keys() if old['runtime'].get(k) != new['runtime'].get(k)}
    if changes - {'architecture', 'worker_sha256', 'browser_sha256', 'os_release_sha256'}:
        raise ValueError('transfer_locale_change_rejected')
    manifests = list((stage/'backup').glob('*/manifest.json'))
    if not (stage/'backup/initial/manifest.json').is_file() or not (stage/'backup'/spec['snapshot']/'manifest.json').is_file():
        raise ValueError('transfer_snapshot_missing')
    for p in manifests:
        # Original records remain intact in quarantine and in the encrypted archive.
        SnapshotReader(expected).verify_snapshot(p.parent)
    if read_json(stage/'backup/credentials/binding.json') != expected:
        raise ValueError('transfer_credential_binding_invalid')
    config = (stage/'network/config.json').read_bytes()
    if hashlib.sha256(config).hexdigest() != old['network_config_sha256'] or config != (stage/'state/network-config.json').read_bytes():
        raise ValueError('transfer_network_binding_invalid')
    primary = read_json(stage/'state/native-auth.json')
    checkpoint = read_json(stage/'backup/credentials/latest.json')
    if primary['owner'] != old['owner'] or checkpoint['record']['owner'] != old['owner'] or checkpoint['environment_id'] != old['environment_id']:
        raise ValueError('transfer_credential_owner_invalid')
    if primary['revision'] < checkpoint['record']['revision']:
        raise ValueError('transfer_stale_primary')
    metadata = read_json(stage/'manifest.json')['metadata']
    if primary['revision'] < metadata['credential_floor']['revision']:
        raise ValueError('transfer_stale_credentials')
    for label, target in targets.items():
        if any(target.iterdir()):
            raise ValueError('transfer_destination_not_empty')
        # Docker initializes volume roots with the image's account UID. The
        # offline helper owns only these new empty roots while copying; do not
        # add broad FOWNER privileges or touch an existing account volume.
        os.chown(target, os.getuid(), os.getgid())
        shutil.copytree(stage/label, target, dirs_exist_ok=True)
    state, backup = targets['state'], targets['backup']
    credential_sha256 = digest(state/'native-auth.json')
    write_json(state/'retention.json', updated)
    write_json(backup/'credentials/binding.json', updated)
    # A committed primary newer than its checkpoint is retained, never rolled back.
    write_json(backup/'credentials/latest.json', {'environment_id': new['environment_id'], 'record': primary})
    for p in backup.glob('*/manifest.json'):
        m = read_json(p)
        record = p.parent/'data/retention.json'
        write_json(record, updated)
        m['binding'] = updated
        m['files']['retention.json'].update(sha256=digest(record), bytes=record.stat().st_size)
        write_json(p, m)
    history = state/'migration-history.json'
    records = read_json(history) if history.exists() else []
    records.append({'at': int(time.time()), 'source_runtime': old['runtime'], 'target_runtime': new['runtime'],
                    'source_image': old['image'], 'target_image': new['image'], 'credential_bytes_unchanged': True})
    write_json(history, records)
    for root in targets.values():
        for p in [root, *root.rglob('*')]:
            os.chown(p, 1001, 1001)
            if p.is_file():
                with p.open('rb') as f:
                    os.fsync(f.fileno())
        for p in sorted([root, *[p for p in root.rglob('*') if p.is_dir()]], key=lambda x:len(x.parts), reverse=True):
            fd = os.open(p, os.O_RDONLY | os.O_DIRECTORY)
            try: os.fsync(fd)
            finally: os.close(fd)
    if digest(state/'native-auth.json') != credential_sha256:
        raise ValueError('transfer_credentials_changed')
    return {'credential_bytes_unchanged': True, 'manifest_sha256': digest(backup/spec['snapshot']/'manifest.json')}


if __name__ == '__main__':
    try:
        print(json.dumps(restore(json.load(sys.stdin))))
    except Exception:
        print('account_transfer_restore_failed', file=sys.stderr)
        sys.exit(1)
