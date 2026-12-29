#!/usr/bin/env python3
"""Build or byte-verify the isolated Saltimbocca Chipped wool research bundle."""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import ExitStack
from dataclasses import dataclass
from fractions import Fraction
from functools import cache
from hashlib import file_digest, sha256
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ADDON = 'saltimbocca_chipped_materials'
TEMPLATE = 'chipped'
APPROVED = 'knitted_tweed_wool'
LIVE = ROOT / 'pack/chipped-brick-wool/resources'
LIVE_JAR = ROOT / 'pack/packwiz/mods/saltimbocca-chipped-brick-wool.jar'
APPROVED_HASH = '02006e05be47195e49a0f7e8a44c87b945b41ec54d25effd9d4936a202613f34'
TEXTILE_HINT = re.compile(r'wool|carpet|linen|cloth|fabric|textile|burlap|quilt|cotton|silk|jute|weav|woven|felt|curtain|pouffe|(?:^|_)rug(?:_|\.)|tapestry|chambray|jacquard|plaid|rustic|tweed|homespun')
DYES = ('white', 'orange', 'magenta', 'light_blue', 'yellow', 'lime', 'pink', 'gray',
        'light_gray', 'cyan', 'purple', 'blue', 'brown', 'green', 'red', 'black')


@dataclass(frozen=True)
class Material:
    slug: str
    namespace: str
    block: str
    label: str

    @property
    def id(self):
        return f'{self.namespace}:{self.block}'


@dataclass(frozen=True)
class Template:
    name: str
    state: dict
    model: dict
    item: dict

    def roles(self):
        yield from ((f'model:{key}', value) for key, value in self.model['textures'].items())
        yield from ((f'ctm:{key}', value) for key, value in self.state.get('ctm_textures', {}).items())

    def files(self):
        return {kind: asset(f'chipped:{self.name}', kind) for kind in ('blockstates', 'models/block', 'models/item')}


MEADOW = tuple(Material('lets-do-meadow', 'meadow', f'{name}_wool', name.title())
               for name in ('chambray', 'jacquard', 'plaid', 'rustic', 'tweed', 'warped'))
LINEN = Material('lets-do-meadow', 'meadow', 'linen', 'Linen')
HOMESPUN = Material('lets-do-alpine-whispers', 'alpinewhispers', 'homespun_wool', 'Homespun')
BURLAP = Material('dusty-decorations', 'dustydecorations', 'burlap_block', 'Burlap')
BREWERY = Material('lets-do-brewery-farmcharm-compat', 'brewery', 'patterned_wool', 'Patterned')
MATERIALS = MEADOW + (LINEN, HOMESPUN, BURLAP)


def asset(id_, kind):
    namespace, name = id_.split(':')
    return f'assets/{namespace}/{kind}/{name}.json'


def texture_path(id_):
    ns, name = id_.split(':')
    return f'assets/{ns}/textures/{name}.png'


def read_json(z, path):
    return json.loads(z.read(path))


def dump(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode()


def png(image):
    buf = BytesIO()
    image.save(buf, format='PNG', compress_level=9)
    return buf.getvalue()


def decode(data):
    with Image.open(BytesIO(data)) as im:
        return im.convert('RGBA')


def luma(rgb):
    return sum(a * b for a, b in zip(rgb, (2126, 7152, 722)))


def ramp(colors):
    """A discrete RGB interpolation path through the actual target swatches."""
    path = [colors[0]]
    for a, b in zip(colors, colors[1:]):
        cursor = list(a)
        # Crossing times of channel rounding thresholds; deterministic tie order.
        events = sorted((Fraction(2 * step + 1, 2 * abs(end - start)), i, 1 if end > start else -1)
                        for i, (start, end) in enumerate(zip(a, b))
                        for step in range(abs(end - start)))
        for _, i, delta in events:
            cursor[i] += delta
            path.append(tuple(cursor))
    return sorted(set(path), key=lambda rgb: (luma(rgb), rgb))


def palette_map(refs, base):
    src = sorted({p[:3] for im in refs for p in im.get_flattened_data()}, key=lambda p: (luma(p), p))
    target = sorted({p[:3] for p in base.get_flattened_data() if p[3]}, key=lambda p: (luma(p), p))
    dst = target if len(target) >= len(src) else ramp(target)
    assert 1 < len(src) <= len(dst)
    # Find the closest strictly increasing sequence of unique destination colors
    # on normalized luminance, keeping both endpoints. This preserves every
    # distinct source color, including in the high-color (39+) wool art.
    lo, hi = luma(src[0]), luma(src[-1])
    low, high = luma(dst[0]), luma(dst[-1])
    states = {0: (0, (0,))}
    for row, rgb in enumerate(src[1:], start=1):
        goal = (luma(rgb) - lo) * (high - low)
        end = len(dst) - (len(src) - row) + 1
        next_states = {}
        best = None
        for col in range(row, end):
            previous = states.get(col - 1)
            if previous is not None and (best is None or previous < best):
                best = previous
            if best is not None and (row != len(src) - 1 or col == len(dst) - 1):
                cost, history = best
                distance = (luma(dst[col]) - low) * (hi - lo) - goal
                next_states[col] = cost + distance**2, (*history, col)
        states = next_states
    return dict(zip(src, (dst[i] for i in states[len(dst) - 1][1])))


def validate(ref, actual, lookup=None):
    assert actual.size == ref.size
    forward, inverse = {}, {}
    for old, new in zip(ref.get_flattened_data(), actual.get_flattened_data(), strict=True):
        assert new[3] == old[3]
        assert forward.setdefault(old[:3], new[:3]) == new[:3]
        if lookup is not None:
            assert new[:3] == lookup[old[:3]]
            assert inverse.setdefault(new[:3], old[:3]) == old[:3]
    return len(forward), len(set(forward.values()))


def load_lock(stack, search):
    locks = json.loads((ROOT / 'pack/lock.json').read_text())['files']
    jars, matched, missing = {}, [], []
    for entry in locks:
        if not entry['path'].endswith('.jar'):
            continue
        name = Path(entry['path']).name
        for directory in search:
            candidate = directory / name
            if not candidate.is_file() or candidate.stat().st_size != entry['size']:
                continue
            with candidate.open('rb') as stream:
                if file_digest(stream, 'sha512').hexdigest() != entry['hashes']['sha512']:
                    continue
            jars[entry['slug']] = stack.enter_context(ZipFile(candidate))
            matched.append({'slug': entry['slug'], 'path': entry['path'], 'sha512': entry['hashes']['sha512']})
            break
        else:
            missing.append({'path': entry['path'], 'sides': entry['sides']})
    assert not any('server' in f['sides'] for f in missing), missing
    return jars, matched, missing


def templates(z, group):
    tags = [f'data/chipped/tags/{kind}/white_{group}.json' for kind in ('item', 'block')]
    refs = read_json(z, tags[0])['values']
    assert refs == read_json(z, tags[1])['values'] and refs[0] == f'white_{group}'
    prefix = 'assets/chipped/blockstates/'
    names = {n for n in z.namelist() if n.startswith(prefix) and n.endswith(f'_white_{group}.json')}
    assert names == {asset(id_, 'blockstates') for id_ in refs[1:]}
    result = {}
    for id_ in sorted(refs[1:]):
        name = id_.split(':')[1]
        state, model, item = (read_json(z, asset(id_, k)) for k in ('blockstates', 'models/block', 'models/item'))
        assert state['variants'] == {'': {'model': f'chipped:block/{name}'}}
        assert item == {'parent': f'chipped:block/{name}'}
        if 'ctm_textures' in state:
            assert set(state['ctm_textures']) == {'center', 'empty', 'horizontal', 'particle', 'vertical'}
            assert state['athena:loader'] == ('athena:ctm' if group == 'wool' else 'athena:carpet_ctm')
        assert set(model['textures']) == ({'all'} if group == 'wool' else {'wool'})
        assert model['parent'] == ('minecraft:block/cube_all' if group == 'wool' else 'minecraft:block/carpet')
        result[name.removesuffix(f'_white_{group}')] = Template(name, state, model, item)
    return result


def loom_audit(jars, local, target_ids):
    recipe_path = 'data/chipped/recipe/loom_table.json'
    contributors = defaultdict(set)
    tables = {}
    for archive, z in jars.items():
        for name in z.namelist():
            if re.fullmatch(r'data/[^/]+/tags/item/.+\.json', name):
                ns, tag = name[5:-5].split('/tags/item/')
                for value in read_json(z, name)['values']:
                    if isinstance(value, dict):
                        value = value['id']
                    contributors[f'{ns}:{tag}'].add(value)
            if re.fullmatch(r'data/[^/]+/recipe/.+\.json', name):
                raw = z.read(name)
                if b'chipped:workbench' not in raw:
                    continue
                recipe = json.loads(raw)
                if recipe.get('type') == 'chipped:workbench':
                    tables[f'{archive}!/{name}'] = recipe['ingredients']

    def resolve(tag, seen):
        if tag in seen:
            return set()
        return set().union(*(resolve(v[1:], seen | {tag}) if v.startswith('#') else {v}
                             for v in contributors[tag]))

    groups = defaultdict(list)
    loom_tables = {k: v for k, v in tables.items() if k.endswith(('/loom_table.json', '/loom.json'))}
    assert 'chipped!/' + recipe_path in loom_tables
    for path, ingredients in tables.items():
        for entry in ingredients:
            if not isinstance(entry, dict):
                raise ValueError((path, entry))
            inputs = resolve(entry['tag'], set()) if 'tag' in entry else {entry['item']}
            for id_ in target_ids & inputs:
                groups[id_].append({'recipe': path, 'ingredient': entry})
    # Local pilot is audited separately; it is not in the upstream lock list.
    tag = f'data/{ADDON}/tags/item/tweed_wool.json'
    recipe = f'data/{ADDON}/recipe/tweed_wool.json'
    approved_members = read_json(local, tag)['values']
    assert approved_members == ['meadow:tweed_wool', f'{ADDON}:{APPROVED}']
    assert read_json(local, recipe) == {'type': 'chipped:workbench', 'ingredients': [{'tag': f'{ADDON}:tweed_wool'}]}
    assert not groups, groups
    return {'upstream_loom_recipes': loom_tables, 'upstream_target_matches_in_any_shipped_workbench': dict(groups),
            'pilot_group': {'recipe': recipe, 'tag': tag, 'members': approved_members}}


def source(jars, material):
    z = jars[material.slug]
    state_path = asset(material.id, 'blockstates')
    model_path = asset(material.id, 'models/block')
    state = read_json(z, state_path)
    assert set(state['variants']) == {''}, material.id
    entries = state['variants']['']
    entries = entries if isinstance(entries, list) else [entries]
    assert {entry['model'] for entry in entries} == {f'{material.namespace}:block/{material.block}'}, material.id
    model = read_json(z, model_path)
    return z, state_path, model_path, model


def comparison(base_images, made, ref, wool):
    bg, ink, subtle = '#161b23', '#f0efe8', '#b7c2ce'
    im = Image.new('RGB', (1030, 900), bg)
    d = ImageDraw.Draw(im)
    title, label, small = (ImageFont.load_default(size=s) for s in (30, 15, 13))
    d.text((24, 20), 'Chipped + Saltimbocca  /  wool and fabrics', fill=ink, font=title)
    d.text((24, 62), 'Exact Chipped patterns in nine fabric palettes / nearest-neighbor texture previews', fill=subtle, font=label)
    columns = ('Chipped', *(m.label for m in MATERIALS))
    for col, name in enumerate(columns):
        d.text((195 + 85 * col, 108), name, fill=ink, font=label, anchor='mt')
    rows = [('Base material', None, None), ('Knitted', 'knitted', 'model:all'),
            ('Bundled', 'bundled', 'model:all'), ('Ribbled', 'ribbled', 'model:all'),
            ('Windmill', 'windmill', 'model:all'), ('Cornered: empty', 'cornered', 'ctm:empty'),
            ('Cornered: center', 'cornered', 'ctm:center'), ('Crafted: vertical', 'crafted', 'ctm:vertical'),
            ('Quilted: horizontal', 'harsh_quilted', 'ctm:horizontal')]
    for row, (label_text, key, role) in enumerate(rows):
        y = 137 + row * 79
        d.text((24, y + 21), label_text, fill=ink, font=label)
        for col in range(len(columns)):
            if key is None:
                if col == 0:
                    d.text((195, y + 22), '-', fill=subtle, font=label, anchor='mt')
                    continue
                image = base_images[MATERIALS[col - 1].id]
            elif col == 0:
                image = ref(dict(wool[key].roles())[role])
            else:
                image = made[MATERIALS[col - 1].id, key, role]
            pos = (163 + 85 * col, y)
            im.paste(image.resize((64, 64), Image.Resampling.NEAREST).convert('RGB'), pos)
            if key == 'knitted' and col == 5:
                d.rectangle((*pos, pos[0] + 63, pos[1] + 63), outline='#f3ca8a', width=2)
    d.text((24, 861), 'Gold outline: approved knitted tweed, byte-for-byte unchanged. CTM rows show individual tiles, not in-game rendering.', fill=subtle, font=small)
    return png(im)


def generate(jars, local, matched, missing):
    z = jars['chipped']
    wool, carpets = templates(z, 'wool'), templates(z, 'carpet')
    assert len(wool) == 20 and wool.keys() == carpets.keys()
    for family in ('wool', 'carpet'):
        for dye in DYES:
            expected = {f'chipped:{p}_{dye}_{family}' for p in wool}
            tags = [read_json(z, f'data/chipped/tags/{kind}/{dye}_{family}.json')['values']
                    for kind in ('item', 'block')]
            assert tags[0] == tags[1] and set(tags[0]) == {f'{dye}_{family}', *expected}
            assert all(asset(i, 'blockstates') in z.namelist() for i in expected)
    assert {k for k, t in wool.items() if 'ctm_textures' in t.state} == {'cornered', 'crafted', 'harsh_quilted'}
    assert all(set(dict(w.roles()).values()) == set(dict(carpets[k].roles()).values()) for k, w in wool.items())
    installed_paths = {n for jar in (*jars.values(), local) for n in jar.namelist()}
    checked_paths = set()
    approved_tex = texture_path(f'{ADDON}:block/{APPROVED}')
    approved_data = local.read(approved_tex)
    assert sha256(approved_data).hexdigest() == APPROVED_HASH and (LIVE / approved_tex).read_bytes() == approved_data
    files, manifest_materials, variants, ctms, made, bases = {}, [], [], {}, {}, {}
    art_hashes = defaultdict(list)

    @cache
    def ref(id_):
        return decode(z.read(texture_path(id_)))

    connected_refs = {tex for w in wool.values() if 'ctm_textures' in w.state for _, tex in w.roles()}
    all_refs = {tex for w in wool.values() for _, tex in w.roles()}
    assert len(connected_refs) == 14 and len(all_refs) == 31
    orphan = 'assets/chipped/textures/block/white_wool/rectangle_white_wool_ctm.png'
    assert orphan in installed_paths and orphan not in {texture_path(t) for t in all_refs}
    # Verify the orphan has no model/state references in any Chipped JSON.
    assert not any(b'block/white_wool/rectangle_white_wool_ctm' in z.read(n) for n in z.namelist()
                   if n.startswith(('assets/chipped/blockstates/', 'assets/chipped/models/')) and n.endswith('.json'))

    for mat in MATERIALS:
        mz, mstate, mmodel, model = source(jars, mat)
        assert model['parent'] in ('block/cube_all', 'minecraft:block/cube_all') and set(model['textures']) == {'all'}
        palette_path = texture_path(model['textures']['all'])
        original = decode(mz.read(palette_path))
        bases[mat.id] = original
        member_tag = [f'minecraft:{kind}/wool' for kind in ('block', 'item')] if mat != BURLAP else []
        for kind in ('block', 'item'):
            assert (mat.id in read_json(mz, f'data/minecraft/tags/{kind}/wool.json')['values']) if member_tag else (
                f'data/minecraft/tags/{kind}/wool.json' not in mz.namelist())
        group = f'{ADDON}:{mat.block}'
        material_records = []
        shared_lut = palette_map([ref(r) for r in sorted(connected_refs)], original)
        png_records = {}
        for key, w in wool.items():
            name = f'{key}_{mat.block}'
            id_ = f'{ADDON}:{name}'
            is_approved = name == APPROVED
            ref_roles = dict(w.roles())
            connected = 'ctm_textures' in w.state
            lut = shared_lut if connected else palette_map([ref(r) for r in sorted(set(ref_roles.values()))], original)
            mapped = {}
            roles = {}
            for role, src_id in ref_roles.items():
                if src_id not in png_records:
                    suffix = src_id.split('block/white_wool/', 1)[1]
                    out_path = approved_tex if is_approved else texture_path(f'{ADDON}:block/{mat.block}/{suffix}')
                    source_im = ref(src_id)
                    if is_approved:
                        output = approved_data
                    else:
                        out = Image.new('RGBA', source_im.size)
                        out.putdata([(*lut[p[:3]], p[3]) for p in source_im.get_flattened_data()])
                        output = png(out)
                        assert out_path not in files and out_path not in installed_paths
                        files[out_path] = output
                    rendered = decode(output)
                    if not is_approved:
                        assert rendered.tobytes() != source_im.tobytes()
                    colors_in, colors_out = validate(source_im, rendered, None if is_approved else lut)
                    pixel_hash = sha256(rendered.tobytes()).hexdigest()
                    art_hashes[pixel_hash].append((out_path, src_id))
                    png_records[src_id] = rendered, {'chipped_path': texture_path(src_id), 'path': out_path,
                        'sha256': sha256(output).hexdigest(), 'dimensions': list(rendered.size),
                        'distinct_rgb': [colors_in, colors_out]}
                rendered, record = png_records[src_id]
                mapped[src_id] = f'{ADDON}:' + record['path'].split('/textures/')[1].removesuffix('.png')
                made[mat.id, key, role] = rendered
                roles[role] = record
            state_path, model_path, item_path = (asset(id_, k) for k in ('blockstates', 'models/block', 'models/item'))
            state = {**w.state, 'variants': {'': {'model': f'{ADDON}:block/{name}'}}}
            if connected:
                state['ctm_textures'] = {r: mapped[t] for r, t in w.state['ctm_textures'].items()}
            model = {**w.model, 'textures': {r: mapped[t] for r, t in w.model['textures'].items()}}
            item = {'parent': f'{ADDON}:block/{name}'}
            for path, document in ((state_path, state), (model_path, model), (item_path, item)):
                assert path not in checked_paths
                checked_paths.add(path)
                if is_approved:
                    assert read_json(local, path) == document
                    assert (LIVE / path).read_bytes() == local.read(path)
                else:
                    assert path not in installed_paths and path not in files
                    files[path] = dump(document)
            variants.append({'source_mod': mat.namespace, 'source_block_id': mat.id,
                'chipped_template_block_id': f'chipped:{w.name}', 'candidate_output_id': id_,
                'status': 'preserved_existing' if is_approved else 'generated_assets',
                'reason': 'Approved pilot, not copied or regenerated.' if is_approved else
                          'Exact Chipped cube model and every referenced CTM tile; palette remap only.' if connected else
                          'Exact Chipped cube pattern; palette remap only.',
                'chipped_template_files': w.files(), 'model_parent': model['parent'],
                'athena_loader': state.get('athena:loader'), 'textures_by_role': roles,
                'output_blockstate': state_path, 'output_block_model': model_path, 'output_item_model': item_path,
                'proposed_tags': member_tag, 'loom_group': group})
            material_records.append(id_)
            if connected:
                ctms[id_] = state['athena:loader']
        manifest_materials.append({'source_mod': mat.namespace, 'source_block_id': mat.id, 'locked_slug': mat.slug,
            'source_blockstate': mstate, 'source_model': mmodel, 'palette_texture': palette_path,
            'source_blockstate_note': 'Random rotations of the same base texture; variants retain the original Chipped orientation.'
                if mat.block == 'plaid_wool' else None,
            'source_tags': member_tag, 'loom_recipe_group': {'workbench': 'chipped:loom_table',
                'id': group, 'serializer': 'chipped:workbench', 'ingredient': {'tag': group},
                'tag_members_after_integration': [mat.id, *material_records],
                'action': 'extend existing item tag; keep existing workbench recipe' if mat.block == 'tweed_wool' else 'add isolated recipe and tag'},
            'runtime_coverage': 'Existing snapshot: compatibility baseline 0 Loom options; approved pilot separately passed.'
                if mat.block == 'tweed_wool' else 'No direct runtime Loom coverage probe for this material.'})

    # Resolve resource IDs as Minecraft does from the staged package root.
    for variant in variants:
        for key in ('output_blockstate', 'output_block_model', 'output_item_model'):
            path = variant[key]
            assert path in files if variant['status'] == 'generated_assets' else path in local.namelist()
        state_path, block_path, item_path = (variant[k] for k in ('output_blockstate', 'output_block_model', 'output_item_model'))
        stage = local if variant['status'] == 'preserved_existing' else None
        state, model, item = (read_json(stage, p) if stage is not None else json.loads(files[p])
                              for p in (state_path, block_path, item_path))
        assert asset(state['variants']['']['model'].replace(':block/', ':'), 'models/block') == block_path
        assert asset(item['parent'].replace(':block/', ':'), 'models/block') == block_path
        assert {texture_path(t) for t in (*model['textures'].values(), *state.get('ctm_textures', {}).values())} == {
            t['path'] for t in variant['textures_by_role'].values()}
        assert all(t['path'] in (local.namelist() if stage is not None else files)
                   for t in variant['textures_by_role'].values())
    # Duplicate roles referencing the same path are deduplicated. Distinct PNG
    # paths with equal decoded pixels are reported, not silently dropped.
    duplicates = [{'rgba_sha256': sha, 'paths': entries} for sha, entries in sorted(art_hashes.items()) if len(entries) > 1]
    for row in duplicates:
        refs = [ref(src).tobytes() for _, src in row['paths']]
        assert len(set(refs)) == 1, row
        row['reason'] = 'Pixel-identical in the original Chipped art; separate original model and CTM paths retained.'
    blocked = blocked_fabrics(jars, wool, carpets)
    all_target_ids = {m.id for m in MATERIALS} | {b['source_block_id'] for b in blocked}
    audit = loom_audit(jars, local, all_target_ids)
    for slug, namespace in (('every-compat', 'every_compat'), ('stone-zone', 'stone_zone')):
        audit[slug] = sorted(n for n in jars[slug].namelist() if f'/{namespace}/modules/chipped/' in n and n.endswith('.class'))
    audit['fabric_breakdown_state_names'] = sorted(n for n in installed_paths if '/blockstates/' in n and
        not n.startswith('assets/chipped/') and TEXTILE_HINT.search(n.rsplit('/', 1)[-1]))
    audit['verified_runtime_evidence'] = {'compat_snapshot': 'run/probe.log under /tmp/salt-everycompat-test-dir: COMPAT-RESULT loom_table meadow:tweed_wool count=0 reversible=true',
        'compat_init': 'Same log: Wood Good Chipped General/Log/Door/Glass use WoodType, Leaves uses LeavesType; Stone Zone Chipped uses StoneType.',
        'pilot_snapshot': 'run/probe.log under /tmp/salt-materials-test-dir: MATERIAL PROBE PASS; checks in pack/chipped-brick-wool/test/MaterialProbe.java.',
        'limit': 'No new runtime checks; other materials, candidate IDs, recipes and Athena connected rendering not runtime-verified.'}
    report = {'schema_version': 1, 'minecraft': '1.21.1 Fabric', 'candidate_namespace': ADDON,
        'lock_verified_jars': matched, 'unavailable_client_only_jars': missing,
        'counts': {'materials': len(MATERIALS), 'meadow_wools': len(MEADOW), 'patterns_each': len(wool),
                   'candidate_wool_family_ids': len(variants), 'new_candidate_ids': len(variants) - 1,
                   'preserved_existing': 1, 'connected_candidate_ids': len(ctms),
                   'new_pngs': sum(p.endswith('.png') for p in files),
                   'new_client_json': sum(p.endswith('.json') for p in files),
                   'blocked_sources': len(blocked), 'blocked_source_template_pairs': sum(len(r['templates']) for r in blocked),
                   'duplicate_png_pixel_groups': len(duplicates)},
        'coverage_audit': audit, 'template_inventory': {'dyes_compared': list(DYES),
            'same_20_pattern_names_in_every_wool_and_carpet_tag': True, 'canonical_source_dye': 'white'},
        'materials': manifest_materials, 'variants': variants, 'blocked': blocked,
        'unused_template_art': [{'path': orphan, 'reason': 'No Chipped blockstate/model reference; Rectangle uses only the base tile.'}],
        'duplicate_png_pixel_groups': duplicates, 'artifact_root': 'generated/',
        'approved_asset_root': 'pack/chipped-brick-wool/resources/',
        'verification': 'Reloaded each PNG and checked dimensions, original alpha, and per-coordinate exact expected RGB. New mappings are injective per matched reference set. Checked output IDs via blockstate/block model/item model against exact local pilot and inspected locked JARs; registry collisions not runtime-verified.'}
    return {**{f'generated/{key}': val for key, val in files.items()}, 'manifest.json': dump(report),
            'comparison.png': comparison(bases, made, ref, wool)}, report['counts']


def blocked_fabrics(jars, wool, carpets):
    blocked = []
    pairs = [(Material(m.slug, m.namespace, m.block.removesuffix('_wool') + '_carpet', m.label), carpets,
              'Extra fray or trim planes/UVs use an independent texture role; Chipped plain carpet and carpet CTM have no exact fringe/trim match.')
             for m in (*MEADOW, LINEN, HOMESPUN)]
    pairs.extend([
        (Material(BURLAP.slug, BURLAP.namespace, 'burlap_carpet', 'Burlap'), carpets,
         'Custom protruding sides and underside use a separate trim texture; no such Chipped carpet role.'),
        (BREWERY, wool, 'Separate base, particles and a dynamically tinted overlay (tintindex 0); no equivalent roles in Chipped cube/CTM.'),
        (Material(BREWERY.slug, BREWERY.namespace, 'patterned_carpet_block', 'Patterned'), carpets,
         'Separate base, particles and a dynamically tinted overlay (tintindex 0); no equivalent roles in Chipped carpet/CTM.'),
    ])
    for mat, candidates, reason in pairs:
        jar, state_path, model_path, model = source(jars, mat)
        parent = model.get('parent')
        geometry = model
        if parent == 'meadow:block/template_fray_carpet':
            geometry = read_json(jar, asset('meadow:template_fray_carpet', 'models/block'))
        face_roles = defaultdict(set)
        for element in geometry.get('elements', []):
            for face, spec in element['faces'].items():
                face_roles[spec['texture'].removeprefix('#')].add((face, spec.get('tintindex')))
        source_tags = []
        item_id = 'brewery:patterned_carpet' if mat.block == 'patterned_carpet_block' else mat.id
        for kind, member in (('block', mat.id), ('item', item_id)):
            for tag_name in ('wool', 'wool_carpets'):
                path = f'data/minecraft/tags/{kind}/{tag_name}.json'
                if path in jar.namelist() and member in read_json(jar, path)['values']:
                    source_tags.append(path)
        blocked.append({'source_mod': mat.namespace, 'source_block_id': mat.id, 'source_item_id': item_id,
            'status': 'blocked_no_exact_roles', 'reason': reason, 'source_blockstate': state_path, 'source_model': model_path,
            'source_model_parent': parent, 'source_tags': source_tags, 'loom_group': None, 'runtime_coverage': 'Not probed.',
            'source_model_elements': len(geometry['elements']),
            'source_roles': {k: {'texture': texture_path(v), 'faces_and_tintindex': sorted(face_roles[k])}
                             for k, v in model['textures'].items()},
            'templates': [{'chipped_template_block_id': f'chipped:{t.name}',
                'candidate_output_id': f'{ADDON}:{key}_{mat.block}', 'chipped_template_files': t.files(),
                'model_parent': t.model['parent'], 'athena_loader': t.state.get('athena:loader'),
                'textures_by_role': {r: texture_path(tex) for r, tex in t.roles()}} for key, t in candidates.items()]})
    for name in ('burlap_awning', 'burlap_sack', 'burlap_slab', 'burlap_stairs'):
        mat = Material(BURLAP.slug, BURLAP.namespace, name, name)
        jar = jars[mat.slug]
        path = asset(mat.id, 'blockstates')
        state = read_json(jar, path)
        models = {p['model'] for v in state['variants'].values() for p in (v if isinstance(v, list) else [v])}
        blocked.append({'source_mod': mat.namespace, 'source_block_id': mat.id, 'status': 'blocked_no_template',
            'reason': 'No equivalent shaped block in the Chipped wool/carpet Loom families.', 'source_blockstate': path,
            'templates': [], 'loom_group': None, 'runtime_coverage': 'Not probed.', 'source_models': [
                {'path': p, 'parent': data.get('parent'), 'textures_by_role': data['textures']}
                for model in sorted(models) for p in [asset(model.replace(':block/', ':'), 'models/block')]
                for data in [read_json(jar, p)]]})
    return blocked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='verify bytes and the exact isolated generated path set')
    parser.add_argument('--jar-dir', action='append', type=Path, required=True,
                        help='directory of original filenames from pack/lock.json; repeat to add client JAR locations')
    args = parser.parse_args()
    with ExitStack() as stack:
        jars, matched, missing = load_lock(stack, args.jar_dir)
        outputs, counts = generate(jars, stack.enter_context(ZipFile(LIVE_JAR)), matched, missing)
    existing = {str(p.relative_to(HERE)) for p in (HERE / 'generated').rglob('*') if p.is_file()}
    expected = {p for p in outputs if p.startswith('generated/')}
    assert not (existing - expected), sorted(existing - expected)
    for relative, data in outputs.items():
        path = HERE / relative
        if args.check:
            assert path.read_bytes() == data, relative
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    print(json.dumps(counts, sort_keys=True))


if __name__ == '__main__':
    main()
