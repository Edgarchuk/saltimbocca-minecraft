#!/usr/bin/env python3
"""Resolve pins from Modrinth, then build Packwiz metadata and two portable exports."""

import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import urllib.parse
import zipfile

ROOT = Path(__file__).resolve().parent
DIST = ROOT.parent / 'dist'
OVERRIDES = ROOT / 'overrides'
HEADERS = 'SaltimboccaPack/0.1 (Modrinth modpack metadata)'
SIDES = {'client': {'client'}, 'server': {'server'}, 'both': {'client', 'server'}}


def get(path):
    return json.loads(subprocess.check_output([
        'curl', '-fsSL', '--retry', '2', '--connect-timeout', '5', '--max-time', '20',
        '-A', HEADERS, 'https://api.modrinth.com/v2/' + path,
    ]))


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def resolve(sel):
    minecraft = sel['minecraft']
    query = urllib.parse.urlencode({'game_versions': json.dumps([minecraft]), 'loaders': '["fabric"]'})
    by_project, records, parent_sides, hard_refs, skipped = {}, {}, {}, {}, []
    roots = [(side, label, ref) for side, slots in sel['roots'].items() for label, ref in slots.items()]

    def select_release(project):
        versions = get(f'project/{project}/version?{query}')
        if not versions:
            raise ValueError(f'No {minecraft} Fabric release for {project}')
        return next((v for v in versions if v['version_type'] == 'release'), versions[0])

    def resolve_root(root):
        side, label, ref = root
        version = get(f'version/{ref}') if len(ref) == 8 and ref.isalnum() else select_release(ref)
        project = get(f"project/{version['project_id']}")
        return side, label, version, project

    def record(v, p):
        if minecraft not in v['game_versions'] or (p['project_type'] != 'resourcepack' and 'fabric' not in v['loaders']):
            raise ValueError(f"Version {v['id']} ({p['title']}) is not approved for {minecraft}/Fabric")
        records[v['project_id']] = (v, p)

    def add_sides(project_id, sides, parent):
        _, p = records[project_id]
        if p['project_type'] == 'resourcepack':
            sides = sides & {'client'}
        else:
            override = sel.get('side-overrides', {}).get(p['slug'])
            if override is not None:
                sides = sides & set(override)
            else:
                sides = {side for side in sides if p.get(side + '_side') != 'unsupported'}
        if not sides:
            raise ValueError(f"{parent} needs {p['slug']} on an unsupported side")
        before = parent_sides.setdefault(project_id, set())
        grew = not sides.issubset(before)
        before.update(sides)
        return grew

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for side, label, version, project in pool.map(resolve_root, roots):
            pid = project['id']
            by_project[pid] = label
            record(version, project)
            if not add_sides(pid, SIDES[side], label):
                raise ValueError(f'Duplicate root {label}')
            if parent_sides[pid] != SIDES[side]:
                raise ValueError(f'Explicit side mismatch for {label}: {parent_sides[pid]} != {side}')

        queue = list(records)
        while queue:
            requested, relations = {}, []
            for pid in queue:
                v, _ = records[pid]
                for dep in v['dependencies']:
                    if dep['dependency_type'] != 'required':
                        continue
                    dv, dp = dep['version_id'], dep['project_id']
                    if not dp:
                        if not dv:
                            skipped.append((v['id'], dep['file_name']))
                            continue
                        dp = get(f'version/{dv}')['project_id']
                    if dv:
                        # Reviewed exception: the published dependency can be narrower than the JAR's Fabric range.
                        dv = sel.get('dependency-pin-overrides', {}).get(v['id'], {}).get(dv, dv)
                        prior = hard_refs.setdefault(dp, dv)
                        if prior != dv:
                            raise ValueError(f'Conflicting hard dependency pins for {dp}: {prior}, {dv}')
                    if dp not in records:
                        requested[dp] = hard_refs.get(dp)
                    relations.append((pid, dp))
            if skipped:
                raise ValueError(f'Unresolved filename-only dependency: {skipped}')

            def resolve_dep(item):
                pid, _ = item
                version = get(f'version/{hard_refs[pid]}') if pid in hard_refs else select_release(pid)
                return version, get(f'project/{pid}')

            for version, project in pool.map(resolve_dep, sorted(requested.items())):
                record(version, project)
            queue = []
            for parent, dp in relations:
                if dp in hard_refs and hard_refs[dp] != records[dp][0]['id']:
                    raise ValueError(f"Pack pin {records[dp][0]['id']} conflicts with required {hard_refs[dp]} for {records[dp][1]['slug']}")
                if add_sides(dp, set(parent_sides[parent]), records[parent][1]['slug']):
                    queue.append(dp)
            queue = list(dict.fromkeys(queue))

    files = []
    for pid, (v, p) in sorted(records.items(), key=lambda item: item[1][1]['slug']):
        f = next((f for f in v['files'] if f['primary']), v['files'][0])
        folder = 'resourcepacks' if p['project_type'] == 'resourcepack' else 'mods'
        if Path(f['filename']).name != f['filename'] or not f['url'].startswith('https://cdn.modrinth.com/'):
            raise ValueError(f"Unexpected filename or source: {f['filename']} {f['url']}")
        files.append({'path': f"{folder}/{f['filename']}", 'slug': p['slug'], 'name': p['title'],
                      'project-id': pid, 'version-id': v['id'], 'version': v['version_number'],
                      'channel': v['version_type'], 'sides': sorted(parent_sides[pid]),
                      'hashes': f['hashes'], 'url': f['url'], 'size': f['size'], 'root': pid in by_project})
    for external in sel.get('external-server-files', []):
        if (external['sides'] != ['server'] or external['source'] != 'curseforge'
                or Path(external['path']).parent.as_posix() != 'mods'
                or not external['url'].startswith('https://edge.forgecdn.net/files/')):
            raise ValueError(f"Unsupported external server file: {external['path']}")
        files.append(external)
    files.sort(key=lambda f: f['slug'])
    if len(files) != len({f['path'] for f in files}):
        raise ValueError('Duplicate installation path')
    return {**{k: sel[k] for k in ('name', 'version', 'minecraft', 'fabric-loader')}, 'files': files}


def zip_create(path, entries, compression=zipfile.ZIP_DEFLATED):
    with zipfile.ZipFile(path, 'w', compression=compression) as z:
        for name, data, mode in sorted(entries):
            zi = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            zi.external_attr = (0o100000 | mode) << 16
            zi.create_system = 3
            zi.compress_type = compression
            z.writestr(zi, data)


def build(lock, pregen_jar=None):
    dist = DIST
    dist.mkdir(exist_ok=True)
    q = lambda s: json.dumps(s, ensure_ascii=False)
    mods = lock['files']
    editable = ROOT / 'packwiz'
    for folder in ('mods', 'resourcepacks'):
        target = editable / folder
        target.mkdir(parents=True, exist_ok=True)
        for previous in target.glob('*.pw.toml'):
            previous.unlink()
    tracked = []
    for f in mods:
        folder, filename = f['path'].split('/', 1)
        side = next(k for k, v in SIDES.items() if v == set(f['sides']))
        text = f"""name = {q(f['name'])}
filename = {q(filename)}
side = {q(side)}
pin = true

[download]
url = {q(f['url'])}
hash-format = "sha512"
hash = {q(f['hashes']['sha512'])}
"""
        if f.get('source') != 'curseforge':
            text += f"""
[update.modrinth]
mod-id = {q(f['project-id'])}
version = {q(f['version-id'])}
"""
        path = f"{folder}/{f['slug']}.pw.toml"
        (editable / path).write_text(text, encoding='utf-8')
        tracked.append((path, sha256(text.encode()), True))
    # Keep the Packwiz hash independent of zlib. This data-only mod also covers singleplayer.
    if not any(f['version-id'] == 'gluadd4G' for f in mods):
        raise ValueError('Recheck the empty polenta recipe before changing Corn Expansion')
    fix = ROOT / 'corn-recipe-fix'
    fix_path = 'mods/saltimbocca-corn-recipe-fix.jar'
    zip_create(editable / fix_path, [(p.relative_to(fix).as_posix(), p.read_bytes(), 0o644)
                                     for p in fix.rglob('*.json')], compression=zipfile.ZIP_STORED)
    fix_data = (editable / fix_path).read_bytes()
    tracked.append((fix_path, sha256(fix_data), False))
    # The imported models, recipe bases and thatch adapter are tied to these donor releases.
    required_materials = {'6h2mVZcb', 'gMXSGm0f', 'rVL93Byz', '9GXlwg7m', 'JfyYsWKP', 'NAjB56fr',
                          'U9SUH5a3', 'IZKgbWxy', 'Si1XB1sv', 'x49Odwme', 'hkiZ4529', 'qLOzS2MF', 'geZa9lJS'}
    if not required_materials.issubset(f['version-id'] for f in mods if set(f['sides']) == SIDES['both']):
        raise ValueError('Recheck the Chipped material families before changing pinned donor mods')
    materials_path = 'mods/saltimbocca-chipped-brick-wool.jar'
    materials_data = (editable / materials_path).read_bytes()
    materials_dir = ROOT / 'chipped-brick-wool'
    materials_source = materials_dir / 'resources'
    expected_materials = {p.relative_to(materials_source).as_posix(): p.read_bytes()
                          for p in materials_source.rglob('*') if p.is_file()}
    expected_materials.update(runpy.run_path(str(materials_dir / 'expand.py'))['resources']())
    with zipfile.ZipFile(editable / materials_path) as jar:
        resources = {entry.filename for entry in jar.infolist() if not entry.is_dir()
                     and not entry.filename.endswith('.class') and not entry.filename.startswith('META-INF/')}
        if resources != expected_materials.keys() or any(jar.read(path) != data for path, data in expected_materials.items()):
            raise ValueError('Chipped Brick & Wool JAR does not match its source resources; rebuild it')
    tracked.append((materials_path, sha256(materials_data), False))
    guide = ROOT / 'saltimbocca-guide'
    guide_path = 'mods/saltimbocca-guide.jar'
    guide_pins = {'7YCANuYC', 'gdB0WW0x', 'JB1fLQnc'}
    if not guide_pins.issubset(f['version-id'] for f in mods if set(f['sides']) == SIDES['both']):
        raise ValueError('Recheck the field guide before changing Hexalia, Lavender or oωo-lib')
    guide_files = [guide / 'fabric.mod.json'] + [
        p for folder in ('assets', 'data') for p in (guide / folder).rglob('*')
        if p.is_file() and not p.name.startswith('.')
    ]
    zip_create(editable / guide_path, [(p.relative_to(guide).as_posix(), p.read_bytes(), 0o644)
                                       for p in guide_files], compression=zipfile.ZIP_STORED)
    guide_data = (editable / guide_path).read_bytes()
    tracked.append((guide_path, sha256(guide_data), False))
    both_local_mods = [(fix_path, fix_data), (materials_path, materials_data), (guide_path, guide_data)]
    cfgs, client_cfgs, server_cfgs = [], [], []
    for f in sorted(OVERRIDES.rglob('*')):
        if f.is_file():
            path, data = f.relative_to(OVERRIDES).as_posix(), f.read_bytes()
            if path.startswith('client/'):
                client_cfgs.append((path.removeprefix('client/'), data, 0o644))
                continue
            if path.startswith('server/'):
                server_cfgs.append((path.removeprefix('server/'), data, 0o644))
                continue
            cfgs.append((path, data, 0o644))
            copy = editable / path
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(data)
            tracked.append((path, sha256(data), False))
    index = 'hash-format = "sha256"\n' + ''.join(
        f'\n[[files]]\nfile = {q(path)}\nhash = {q(h)}\n' + ('metafile = true\n' if meta else '')
        for path, h, meta in sorted(tracked))
    (editable / 'index.toml').write_text(index, encoding='utf-8')
    (editable / 'pack.toml').write_text(f"""name = {q(lock['name'])}
version = {q(lock['version'])}
pack-format = "packwiz:1.1.0"

[index]
file = "index.toml"
hash-format = "sha256"
hash = {q(sha256(index.encode()))}

[versions]
minecraft = {q(lock['minecraft'])}
fabric = {q(lock['fabric-loader'])}
""", encoding='utf-8')
    idx = {'formatVersion': 1, 'game': 'minecraft', 'versionId': lock['version'],
           'name': lock['name'], 'summary': 'Saltimbocca SMP pilot: Let’s Do, adventures and classes.',
           'dependencies': {'minecraft': lock['minecraft'], 'fabric-loader': lock['fabric-loader']},
           'files': [{'path': f['path'], 'hashes': {k: f['hashes'][k] for k in ('sha1', 'sha512')},
                      'downloads': [f['url']], 'fileSize': f['size'],
                      'env': {s: 'required' if s in f['sides'] else 'unsupported' for s in ('client', 'server')}}
                     for f in mods if f.get('source') != 'curseforge']}
    prefix = 'saltimbocca-' + lock['version']
    zip_create(dist / (prefix + '.mrpack'), [('modrinth.index.json', json.dumps(idx, ensure_ascii=False, indent=2).encode(), 0o644)] +
               [('overrides/' + path, data, 0o644) for path, data in both_local_mods] +
               [('overrides/' + p, data, mode) for p, data, mode in cfgs] +
               [('client-overrides/' + p, data, mode) for p, data, mode in client_cfgs] +
               [('server-overrides/' + p, data, mode) for p, data, mode in server_cfgs])
    server = ROOT / 'server'
    local_mods = [('local-mods/' + Path(path).name, data, 0o644) for path, data in both_local_mods]
    if pregen_jar is not None:
        metadata = read_json(ROOT / 'player-pregen' / 'fabric.mod.json')
        with zipfile.ZipFile(pregen_jar) as jar:
            if json.loads(jar.read('fabric.mod.json')) != metadata:
                raise ValueError('Idle Pregen JAR metadata does not match the source')
        mod_path = f"local-mods/saltimbocca-player-pregen-{metadata['version']}.jar"
        local_mods.append((mod_path, pregen_jar.read_bytes(), 0o644))
    names = ('OPERATIONS.md', 'install.py', 'saltimbocca.service', 'server.properties.example', 'start.sh')
    zip_create(dist / (prefix + '-server.zip'), [(name, (server / name).read_bytes(), 0o755 if name.endswith('.sh') else 0o644)
                                                for name in names] +
               [('lock.json', json.dumps(lock, ensure_ascii=False, indent=2).encode(), 0o644)] + cfgs + server_cfgs + local_mods)
    print(f"{len(mods)} locked files; " + ', '.join(f"{s}: {sum(s in f['sides'] for f in mods)}" for s in ('client', 'server')))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resolve', action='store_true', help='Refresh dependency pins from Modrinth; review lock diff')
    parser.add_argument('--pregen-jar', type=Path, help='Include the compiled Idle Pregen JAR in the server export')
    args = parser.parse_args()
    if args.resolve:
        write_json(ROOT / 'lock.json', resolve(read_json(ROOT / 'selection.json')))
    build(read_json(ROOT / 'lock.json'), args.pregen_jar)
