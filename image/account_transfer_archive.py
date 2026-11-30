"""Password-protected, self-contained account snapshots. No network or account calls.

Only stopped account volumes may be passed to pack(). Callers own admission/drain.
Import authenticates the complete ciphertext before extracting into a new directory.
"""
import gzip
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import sys
import tarfile
import tempfile

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b'CPA-ACCOUNT-TRANSFER-1\n'
CHUNK = 1024 * 1024
MAX_PACKED = 8 * 1024**3
MAX_EXPANDED = 16 * 1024**3
MAX_FILES = 200000
ROOTS = ('state', 'backup', 'network')
VOLATILE = {'.retention.lock', 'profile.lock', 'native.lock',
            'chromium-profile/SingletonLock', 'chromium-profile/SingletonCookie',
            'chromium-profile/SingletonSocket'}


def key(password, salt):
    if not isinstance(password, str) or not 12 <= len(password.encode()) <= 1024:
        raise ValueError('transfer_password_length')
    return Scrypt(salt=salt, length=32, n=32768, r=8, p=1).derive(password.encode())


def safe_name(name):
    p = PurePosixPath(name)
    if not name or p.is_absolute() or '..' in p.parts or str(p) != name or '\\' in name:
        raise ValueError('transfer_unsafe_path')
    if p.parts[0] not in ROOTS:
        raise ValueError('transfer_unexpected_root')
    return p


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(CHUNK), b''):
            h.update(block)
    return h.hexdigest()


def pack(roots, metadata, password, output):
    if set(roots) != set(ROOTS):
        raise ValueError('transfer_roots_required')
    salt, nonce = os.urandom(16), os.urandom(12)
    header = MAGIC + salt + nonce
    crypt = Cipher(algorithms.AES(key(password, salt)), modes.GCM(nonce)).encryptor()
    crypt.authenticate_additional_data(header)
    output.write(header)
    class Writer:
        size = 0
        def write(self, data):
            self.size += len(data)
            if self.size > MAX_PACKED:
                raise ValueError('transfer_size_limit')
            output.write(crypt.update(data))
            return len(data)
    manifest = {'schema': 1, 'metadata': metadata, 'files': {}, 'directories': [], 'omitted_volatile': []}
    total = count = 0
    with gzip.GzipFile(fileobj=Writer(), mode='wb', mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode='w|', format=tarfile.PAX_FORMAT) as archive:
            for label in ROOTS:
                root = Path(roots[label])
                if not root.is_dir() or root.is_symlink():
                    raise ValueError('transfer_root_missing')
                for path in [root, *sorted(root.rglob('*'))]:
                    rel = path.relative_to(root).as_posix()
                    name = label if rel == '.' else label + '/' + rel
                    safe_name(name)
                    if label == 'state' and rel in VOLATILE:
                        manifest['omitted_volatile'].append(name)
                        continue
                    info = path.lstat()
                    count += 1
                    if count > MAX_FILES:
                        raise ValueError('transfer_file_limit')
                    entry = tarfile.TarInfo(name)
                    if stat.S_ISDIR(info.st_mode):
                        entry.type = tarfile.DIRTYPE
                        entry.mode = 0o700
                        archive.addfile(entry)
                        manifest['directories'].append(name)
                    elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                        total += info.st_size
                        if total > MAX_EXPANDED:
                            raise ValueError('transfer_expanded_limit')
                        entry.size, entry.mode = info.st_size, (0o700 if info.st_mode & 0o100 else 0o600)
                        before = digest(path)
                        with path.open('rb') as f:
                            archive.addfile(entry, f)
                        if path.stat().st_size != info.st_size or digest(path) != before:
                            raise ValueError('transfer_source_changed')
                        manifest['files'][name] = {'bytes': entry.size, 'sha256': before, 'mode': entry.mode}
                    else:
                        raise ValueError('transfer_unsafe_file')
            raw = json.dumps(manifest, sort_keys=True).encode()
            if len(raw) > 64 * CHUNK:
                raise ValueError('transfer_manifest_limit')
            entry = tarfile.TarInfo('manifest.json')
            entry.mode, entry.size = 0o600, len(raw)
            archive.addfile(entry, io.BytesIO(raw))
    output.write(crypt.finalize())
    output.write(crypt.tag)
    output.flush()
    return {'files': len(manifest['files']), 'bytes': total, 'omitted_volatile': manifest['omitted_volatile']}


def unpack(source, password, destination):
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise ValueError('transfer_destination_exists')
    header = source.read(len(MAGIC) + 28)
    if len(header) != len(MAGIC) + 28 or not header.startswith(MAGIC):
        raise ValueError('transfer_format_invalid')
    crypt = Cipher(algorithms.AES(key(password, header[len(MAGIC):len(MAGIC)+16])),
                   modes.GCM(header[-12:])).decryptor()
    crypt.authenticate_additional_data(header)
    # Disk-backed quarantine, not unbounded RAM; never write account volumes here.
    with tempfile.TemporaryDirectory(prefix='.transfer-', dir=destination.parent) as scratch:
        scratch = Path(scratch)
        scratch.chmod(0o700)
        compressed = scratch/'verified.gz'
        total, tail = 0, b''
        with compressed.open('xb') as f:
            for block in iter(lambda: source.read(CHUNK), b''):
                total += len(block)
                if total > MAX_PACKED + 16:
                    raise ValueError('transfer_size_limit')
                buf = tail + block
                if len(buf) > 16:
                    f.write(crypt.update(buf[:-16]))
                    tail = buf[-16:]
                else:
                    tail = buf
            if len(tail) != 16:
                raise ValueError('transfer_truncated')
            f.write(crypt.finalize_with_tag(tail))
        stage = scratch/'data'
        stage.mkdir(mode=0o700)
        seen, files, directories, expanded, manifest = set(), {}, [], 0, None
        with tarfile.open(compressed, mode='r|gz') as archive:
            for entry in archive:
                name = entry.name
                if name in seen or len(seen) >= MAX_FILES + 1:
                    raise ValueError('transfer_duplicate_or_file_limit')
                seen.add(name)
                expanded += entry.size
                if entry.size < 0 or expanded > MAX_EXPANDED + 64 * CHUNK:
                    raise ValueError('transfer_expanded_limit')
                if name == 'manifest.json':
                    if not entry.isfile() or entry.size > 64 * CHUNK:
                        raise ValueError('transfer_manifest_invalid')
                    manifest = json.load(archive.extractfile(entry))
                    continue
                rel = safe_name(name)
                path = stage/rel
                if entry.isdir():
                    path.mkdir(mode=0o700, parents=True, exist_ok=True)
                    directories.append(name)
                elif entry.isfile():
                    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    h, size = hashlib.sha256(), 0
                    with archive.extractfile(entry) as inp, path.open('xb') as out:
                        for block in iter(lambda: inp.read(CHUNK), b''):
                            size += len(block); h.update(block); out.write(block)
                    path.chmod(0o700 if entry.mode & 0o100 else 0o600)
                    files[name] = {'bytes': size, 'sha256': h.hexdigest(), 'mode': path.stat().st_mode & 0o777}
                else:
                    raise ValueError('transfer_unsafe_file')
        if not isinstance(manifest, dict) or manifest.get('schema') != 1 or manifest.get('files') != files or manifest.get('directories') != directories:
            raise ValueError('transfer_manifest_mismatch')
        if not all((stage/r).is_dir() for r in ROOTS):
            raise ValueError('transfer_roots_required')
        (stage/'manifest.json').write_text(json.dumps(manifest, sort_keys=True))
        (stage/'manifest.json').chmod(0o600)
        os.rename(stage, destination)
        return manifest


def main():
    os.umask(0o077)
    options = json.loads(sys.stdin.buffer.readline(16 * CHUNK))
    if options['action'] == 'pack':
        pack({k: '/'+k if k != 'network' else '/network-config' for k in ROOTS},
             options['metadata'], options['password'], sys.stdout.buffer)
    elif options['action'] == 'unpack':
        manifest = unpack(sys.stdin.buffer, options['password'], '/transfer/verified')
        print(json.dumps(manifest['metadata']))
    else:
        raise ValueError('transfer_action_invalid')


if __name__ == '__main__':
    try:
        main()
    except Exception:
        # Never echo secret-bearing metadata, file contents or the password.
        print('account_transfer_failed', file=sys.stderr)
        sys.exit(1)
