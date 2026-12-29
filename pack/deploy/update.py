#!/usr/bin/env python3
"""Poll a public release, stage it, and transactionally replace a stopped Saltimbocca instance."""

import argparse
from dataclasses import dataclass
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import socket
import stat
import subprocess
import tempfile
import time
import zipfile

REPO = 'Edgarchuk/saltimbocca-minecraft'
TAG = re.compile(r'v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-([0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*))?')
UNIT = 'saltimbocca.service'
USER = 'saltimbocca'
DOWNLOAD_USER = 'nobody'
TCP, UDP = 25565, 24454
TABLE = 'saltimbocca_deploy'
IDLE = 300
MAX_ARCHIVE = 16 * 1024 * 1024


@dataclass(frozen=True)
class Release:
    tag: str
    digest: str
    url: str


def version(tag):
    match = TAG.fullmatch(tag)
    if match is None:
        raise ValueError(f'Unsupported tag: {tag}')
    major, minor, patch, suffix = match.groups()
    suffix_key = () if suffix is None else tuple((0, int(x)) if x.isdecimal() else (1, x) for x in suffix.split('.'))
    return int(major), int(minor), int(patch), suffix is None, suffix_key


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def capture(*args):
    return run(*args, text=True, stdout=subprocess.PIPE, timeout=15).stdout.strip()


def curl(url, dest, limit):
    run('curl', '-fsSL', '--proto', '=https', '--proto-redir', '=https', '--connect-timeout', '5',
        '--max-time', '45', '--max-filesize', str(limit), '-o', str(dest), url, timeout=50)
    if dest.stat().st_size > limit:
        raise ValueError('Response too large')


def newest(current):
    with tempfile.TemporaryDirectory() as work:
        response = Path(work) / 'response'
        curl(f'https://api.github.com/repos/{REPO}/releases?per_page=100', response, 8 * MAX_ARCHIVE)
        entries = json.loads(response.read_bytes())
    releases = [entry for entry in entries if not entry['draft'] and TAG.fullmatch(entry['tag_name'])]
    if not releases:
        return None
    entry = max(releases, key=lambda x: version(x['tag_name']))
    tag = entry['tag_name']
    if version(tag) <= version(current):
        return None
    name = f'saltimbocca-{tag[1:]}-server.zip'
    expected_url = f'https://github.com/{REPO}/releases/download/{tag}/{name}'
    asset = next((a for a in entry['assets'] if a['name'] == name and a['state'] == 'uploaded'), None)
    if asset is None or asset['browser_download_url'] != expected_url or not re.fullmatch(r'sha256:[a-f0-9]{64}', asset.get('digest') or ''):
        raise ValueError(f'{tag} has no verified server asset yet')
    return Release(tag, asset['digest'], expected_url)


def path_parts(name):
    parts = PurePosixPath(name).parts
    if not parts or str(PurePosixPath(name)) != name or any(part in ('/', '..', '.') for part in parts) or '\\' in name:
        raise ValueError(f'Invalid path: {name}')
    return parts


def config_path(name):
    parts = path_parts(name)
    if len(parts) < 2 or parts[0] != 'config' or parts[1] in ('voicechat',) or parts[1].startswith('saltimbocca-idle-pregen.'):
        raise ValueError(f'Not a managed config: {name}')
    return parts


def unpack(archive, dest, tag):
    allowed = {'lock.json', 'OPERATIONS.md', 'install.py', 'start.sh', 'server.properties.example', 'saltimbocca.service'}
    pregen = re.compile(r'local-mods/saltimbocca-player-pregen-[0-9]+\.[0-9]+\.[0-9]+\.jar')
    # The verified release ZIP declares its bundled JARs by membership in this
    # flat directory. Do not require a host-side change for each new mod.
    local_mod = re.compile(r'local-mods/[A-Za-z0-9][A-Za-z0-9._+-]*\.jar')
    with zipfile.ZipFile(archive) as source:
        files = source.infolist()
        if len(files) > 1024 or sum(f.file_size for f in files) > MAX_ARCHIVE:
            raise ValueError('Archive expands beyond permitted limits')
        names = set()
        for f in files:
            parts = path_parts(f.filename)
            if f.filename in names or f.is_dir() or stat.S_ISLNK(f.external_attr >> 16):
                raise ValueError(f'Unsupported ZIP entry: {f.filename}')
            names.add(f.filename)
            if parts[0] == 'config':
                config_path(f.filename)
            elif parts[0] == 'local-mods':
                if not local_mod.fullmatch(f.filename) or (f.filename.startswith('local-mods/saltimbocca-player-pregen-') and not pregen.fullmatch(f.filename)):
                    raise ValueError(f'Unexpected local mod path: {f.filename}')
            elif f.filename not in allowed:
                raise ValueError(f'Unexpected package entry: {f.filename}')
            target = dest.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read(f))
    if sum(bool(pregen.fullmatch(name)) for name in names) != 1:
        raise ValueError('Release must contain exactly one Idle Pregen JAR')
    lock = json.loads((dest / 'lock.json').read_bytes())
    if 'v' + lock['version'] != tag:
        raise ValueError('Release tag does not match the archive')
    return sorted(n for n in names if n.startswith('config/'))


def packet_int(n):
    data = bytearray()
    while n >= 128:
        data.append((n & 127) | 128)
        n >>= 7
    return bytes(data + bytes([n]))


def read_int(stream):
    n = 0
    for shift in range(0, 35, 7):
        piece = stream.read(1)
        if not piece:
            raise ValueError('Incomplete VarInt')
        n |= (piece[0] & 127) << shift
        if piece[0] < 128:
            return n
    raise ValueError('Oversized VarInt')


def players():
    host = b'localhost'
    handshake = b'\x00' + packet_int(767) + packet_int(len(host)) + host + TCP.to_bytes(2, 'big') + b'\x01'
    with socket.create_connection(('127.0.0.1', TCP), timeout=3) as sock:
        sock.sendall(packet_int(len(handshake)) + handshake + b'\x01\x00')
        with sock.makefile('rb') as stream:
            length = read_int(stream)
            if not 0 < length <= 65536 or read_int(stream) != 0:
                raise ValueError('Invalid Minecraft status packet')
            size = read_int(stream)
            if not 0 < size < length:
                raise ValueError('Invalid Minecraft status length')
            count = json.loads(stream.read(size))['players']['online']
            if type(count) is not int or count < 0:
                raise ValueError('Invalid Minecraft player count')
            return count


def idle():
    try:
        invocation = capture('systemctl', 'show', '-p', 'InvocationID', '--value', UNIT)
        uptime = int(capture('systemctl', 'show', '-p', 'ActiveEnterTimestampMonotonic', '--value', UNIT))
        if not invocation or uptime == 0 or time.clock_gettime(time.CLOCK_MONOTONIC) - uptime / 1e6 < IDLE:
            return False
        activity = capture('journalctl', '--no-pager', '-q', '-o', 'cat', f'_SYSTEMD_INVOCATION_ID={invocation}',
                           '--since', f'{IDLE} seconds ago')
        return not re.search(r'logged in with entity id|joined the game|lost connection: Disconnected', activity) and players() == 0
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return False


def gate(enable):
    present = subprocess.run(['nft', 'list', 'table', 'inet', TABLE], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10).returncode == 0
    if enable and not present:
        rules = f'''add table inet {TABLE}
add chain inet {TABLE} players {{ type filter hook input priority -10; policy accept; }}
add rule inet {TABLE} players iifname != "lo" tcp dport {TCP} ct state new drop
add rule inet {TABLE} players iifname != "lo" udp dport {UDP} drop
'''
        run('nft', '-f', '-', input=rules, text=True, timeout=10)
    elif not enable and present:
        run('nft', 'delete', 'table', 'inet', TABLE, timeout=10)


def safe_target(root, parts):
    target = root
    for part in parts:
        target /= part
        if target.is_symlink():
            raise ValueError(f'Refusing to overwrite a symlink: {target}')
    return target


def apply_payload(candidate, payload, package, managed):
    """Apply mods and only tracked config paths to a stopped server copy."""
    owned = candidate / '.saltimbocca-managed-configs'
    if owned.is_symlink():
        raise ValueError('Managed config index must not be a symlink')
    previous = set(owned.read_text().splitlines()) if owned.exists() else set()
    for name in previous - set(managed):
        safe_target(candidate, config_path(name)).unlink(missing_ok=True)
    for name in managed:
        target = safe_target(candidate, config_path(name))
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            target.unlink()
        shutil.copyfile(package / name, target)
    mods = safe_target(candidate, ('mods',))
    shutil.rmtree(mods)
    shutil.copytree(payload / 'mods', mods, symlinks=True)
    launcher = safe_target(candidate, ('fabric-server.jar',))
    launcher.unlink()
    shutil.copyfile(payload / 'fabric-server.jar', launcher)
    owned.write_text('\n'.join(managed) + ('\n' if managed else ''))


def write_state(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', delete=False) as out:
        out.write(value + '\n')
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, path)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Updater:
    def __init__(self, base):
        self.base = base
        self.live = base / 'run'
        self.state = base / 'deploy-state'
        self.state.mkdir(mode=0o700, exist_ok=True)
        self.stage = base / 'deploy-staging'
        self.stage.mkdir(mode=0o755, exist_ok=True)
        self.installed = self.state / 'installed'
        self.pending = self.state / 'pending'
        self.previous = self.state / 'previous'
        self.candidate = self.state / 'candidate'

    def prepare(self, release):
        marker = self.state / 'staged'
        key = f'{release.tag} {release.digest}'
        package, payload = self.stage / 'package', self.stage / 'payload'
        configs_path = self.state / 'configs'
        if not marker.exists() or marker.read_text().strip() != key:
            marker.unlink(missing_ok=True)
            for path in (package, payload):
                if path.exists():
                    shutil.rmtree(path)
                path.mkdir(mode=0o755)
            with tempfile.TemporaryDirectory(dir=self.state) as tmp:
                archive = Path(tmp) / 'server.zip'
                curl(release.url, archive, MAX_ARCHIVE)
                with archive.open('rb') as f:
                    actual = hashlib.file_digest(f, 'sha256').hexdigest()
                if 'sha256:' + actual != release.digest:
                    raise ValueError('Release asset hash mismatch')
                configs = unpack(archive, package, release.tag)
            # Never run the Python or shell scripts from the downloaded archive.
            shutil.copyfile(Path(__file__).with_name('install.py'), package / 'install.py')
            shutil.chown(payload, user=DOWNLOAD_USER)
            run('runuser', '-u', DOWNLOAD_USER, '--', 'python3', str(package / 'install.py'), str(payload), timeout=600)
            # tempfile-based downloads are private to the staging account. Keep them
            # isolated here; the stopped candidate copy will belong to Minecraft.
            launcher = payload / 'fabric-server.jar'
            if launcher.is_symlink() or not launcher.is_file():
                raise ValueError('Staged launcher must be a regular file')
            write_state(configs_path, '\n'.join(configs))
            write_state(marker, key)
        return package, payload, configs_path.read_text().strip().splitlines()

    def ports_match(self):
        properties = dict(line.split('=', 1) for line in (self.live / 'server.properties').read_text().splitlines() if '=' in line and not line.startswith('#'))
        voice = self.live / 'config/voicechat/voicechat-server.properties'
        voice_ports = re.findall(r'(?m)^port=(\d+)\s*$', voice.read_text()) if voice.exists() else []
        return properties.get('server-port', str(TCP)) == str(TCP) and properties.get('enable-status', 'true') == 'true' and voice_ports in ([], [str(UDP)])

    def restore_files(self):
        if self.previous.exists():
            if self.live.exists():
                shutil.rmtree(self.live)
            self.previous.rename(self.live)
        if self.candidate.exists():
            shutil.rmtree(self.candidate)

    def recover_at_boot(self):
        if self.pending.exists():
            tag = self.pending.read_text().strip()
            if self.installed.read_text().strip() != tag:
                self.restore_files()
                write_state(self.state / ('failed-' + tag), tag)
            self.pending.unlink()
        gate(False)

    def recover(self):
        if not self.pending.exists():
            gate(False)
            return
        tag = self.pending.read_text().strip()
        if self.installed.read_text().strip() == tag:
            gate(False)
            self.pending.unlink()
            return
        if self.previous.exists():
            run('systemctl', 'stop', UNIT, timeout=150)
        self.restore_files()
        run('systemctl', 'start', UNIT, timeout=150)
        self.healthy()
        write_state(self.state / ('failed-' + tag), tag)
        gate(False)
        self.pending.unlink()
        print(f'Rolled back {tag}')

    def healthy(self):
        deadline = time.monotonic() + 240
        invocation = capture('systemctl', 'show', '-p', 'InvocationID', '--value', UNIT)
        while invocation and time.monotonic() < deadline:
            if capture('systemctl', 'show', '-p', 'InvocationID', '--value', UNIT) != invocation:
                break
            if subprocess.run(['systemctl', 'is-active', '--quiet', UNIT], timeout=10).returncode != 0:
                break
            try:
                ready = capture('journalctl', '--no-pager', '-q', '-o', 'cat', f'_SYSTEMD_INVOCATION_ID={invocation}',
                                '--grep', r'Done \([0-9.]+s\)! For help', '-n', '1')
                if ready and players() == 0:
                    return
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                pass
            time.sleep(3)
        raise RuntimeError(f'{UNIT} never reached Ready with a working status ping')

    def switch(self, tag, package, payload, managed):
        if not self.ports_match() or not idle():
            return
        gate(True)
        try:
            # Refuse to stop if a login or established player connection predates the gate.
            if capture('ss', '-Htn', 'state', 'established', f'( sport = :{TCP} )') or not idle():
                gate(False)
                return
            # Previous successful deployment is kept until the next deployment begins.
            # Delete it before writing pending: recovery must never mistake it for this rollback.
            if self.previous.exists():
                shutil.rmtree(self.previous)
            write_state(self.pending, tag)
            run('systemctl', 'stop', UNIT, timeout=150)
            if subprocess.run(['systemctl', 'is-active', '--quiet', UNIT], timeout=10).returncode == 0:
                raise RuntimeError('Server is still running')
            used = int(capture('du', '-sb', str(self.live)).split()[0])
            if shutil.disk_usage(self.base).free < used + 1024**3:
                raise RuntimeError('Not enough disk space for a world-preserving backup')
            run('cp', '-a', '--reflink=auto', '--', str(self.live), str(self.candidate), timeout=600)
            apply_payload(self.candidate, payload, package, managed)
            run('chown', '-Rh', f'{USER}:{USER}', str(self.candidate), timeout=120)
            self.live.rename(self.previous)
            self.candidate.rename(self.live)
            run('systemctl', 'start', UNIT, timeout=150)
            self.healthy()
            write_state(self.installed, tag)
            gate(False)
            self.pending.unlink()
            print(f'Installed {tag}')
        except BaseException:
            self.recover()
            raise

    def tick(self):
        if self.pending.exists():
            gate(True)
        self.recover()
        release = newest(self.installed.read_text().strip())
        if release is None or (self.state / ('failed-' + release.tag)).exists():
            return
        package, payload, managed = self.prepare(release)
        self.switch(release.tag, package, payload, managed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--baseline', help='Record the current version without deploying anything')
    modes.add_argument('--recover-at-boot', action='store_true', help='Restore files before Minecraft starts')
    parser.add_argument('--base', default=Path('/srv/minecraft/saltimbocca'), type=Path)
    args = parser.parse_args()
    updater = Updater(args.base)
    with (updater.state / 'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.baseline is not None:
            version(args.baseline)
            if updater.installed.exists():
                parser.error('Baseline is already set')
            write_state(updater.installed, args.baseline)
        elif args.recover_at_boot:
            updater.recover_at_boot()
        else:
            updater.tick()


if __name__ == '__main__':
    main()
