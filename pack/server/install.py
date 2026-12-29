#!/usr/bin/env python3
"""Install the locked server-side files into a separate directory; no world is created."""

import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha512').hexdigest()


def fetch(url, target, expected=None, size=None):
    if target.is_file() and (expected is None or digest(target) == expected):
        return
    if target.exists():
        raise SystemExit(f'Existing file differs from the lock: {target}; move it out before retrying')
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix='download-', delete=False) as staging:
        stage = Path(staging.name)
    try:
        subprocess.run(['curl', '-fsSL', '--retry', '3', '--connect-timeout', '10', '--max-time', '180',
                        '-o', str(stage), url], check=True)
        if expected and (stage.stat().st_size != size or digest(stage) != expected):
            raise ValueError(f'Size or SHA-512 does not match the lock: {target.name}')
        stage.replace(target)
    finally:
        stage.unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', nargs='?', default='run', type=Path)
    args = p.parse_args()
    root = args.directory.resolve()
    mods = root / 'mods'
    mods.mkdir(parents=True, exist_ok=True)
    lock = json.loads((HERE / 'lock.json').read_text(encoding='utf-8'))
    files = [f for f in lock['files'] if 'server' in f['sides']]
    local_mods = sorted((HERE / 'local-mods').glob('saltimbocca-player-pregen-*.jar'))
    if len(local_mods) > 1:
        p.error('Only one Idle Pregen JAR is supported')
    recipe_fix = HERE / 'local-mods' / 'saltimbocca-corn-recipe-fix.jar'
    if not recipe_fix.is_file():
        p.error('Missing Corn Expansion recipe fix; extract the complete pilot test archive')
    local_mods.extend([recipe_fix, HERE / 'local-mods' / 'saltimbocca-chipped-brick-wool.jar'])
    if not local_mods[-1].is_file():
        p.error('Missing Chipped Brick & Wool; extract the complete pilot test archive')
    if any(f['slug'] == 'lavender' for f in files):
        guide = HERE / 'local-mods' / 'saltimbocca-guide.jar'
        if not guide.is_file():
            p.error('Missing Saltimbocca field guide; extract the complete server archive')
        local_mods.append(guide)
    expected_names = {Path(f['path']).name for f in files} | {f.name for f in local_mods}
    unexpected = [f.name for f in mods.glob('*.jar') if f.name not in expected_names]
    if unexpected:
        p.error('Unknown JARs in target mods/: ' + ', '.join(sorted(unexpected)))

    def install(f):
        path = Path(f['path'])
        base_url = ('https://edge.forgecdn.net/files/' if f.get('source') == 'curseforge'
                    else 'https://cdn.modrinth.com/')
        if path.parent.as_posix() != 'mods' or not f['url'].startswith(base_url):
            raise ValueError(f'Unexpected path or URL: {f["path"]}')
        fetch(f['url'], mods / path.name, f['hashes']['sha512'], f['size'])

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(install, files))
    for src in local_mods:
        dst = mods / src.name
        if dst.exists():
            if digest(dst) != digest(src):
                p.error(f'Existing local mod differs: {dst}')
        else:
            shutil.copy2(src, dst)
    installer = '2.0.1'
    fetch(f"https://meta.fabricmc.net/v2/versions/loader/{lock['minecraft']}/{lock['fabric-loader']}/{installer}/server/jar",
          root / 'fabric-server.jar')
    for source, target in [(HERE / 'server.properties.example', root / 'server.properties'),
                           (HERE / 'start.sh', root / 'start.sh')]:
        if not target.exists():
            shutil.copy2(source, target)
    source_cfg = HERE / 'config'
    for src in source_cfg.rglob('*'):
        if src.is_file():
            dst = root / 'config' / src.relative_to(source_cfg)
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
    print(f'{len(files)} verified server files in {root}. No world was started.')
    print('Set the administrator options in server.properties and review the Minecraft EULA before starting.')


if __name__ == '__main__':
    main()
