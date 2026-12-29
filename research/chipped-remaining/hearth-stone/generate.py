#!/usr/bin/env python3
"""Index locked JARs; recolor full Chipped tag families and preserve their exact model roles."""
import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha512
from io import BytesIO
import json
from pathlib import Path
import shutil
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HEARTH = 'hearth_and_timber'
NS = 'saltimbocca_chipped_materials'
RGB = tuple[int, int, int]


@dataclass(frozen=True)
class Family:
    material: str
    reference: str
    reason: str

    @property
    def source(self):
        return f'{HEARTH}:{self.material}'

    @property
    def tag(self):
        return f'chipped:{self.reference}'


FAMILIES = (
    Family('splitstone', 'stone', 'Neutral quarry stone; five exact grey swatches.'),
    Family('mossy_splitstone', 'mossy_cobblestone', 'Independently craftable moss treatment; exact green ramp and distinct neutral ramp.'),
    Family('groutless_rubblestone', 'cobblestone', 'Exposed dark rubble palette; no cream grout.'),
    Family('pointed_rubblestone', 'cobblestone', 'Dark rubble and three lighter mortar swatches.'),
    Family('plastered_rubblestone', 'cobblestone', 'Dark rubble and a broader, brighter plaster ramp.'),
    Family('covered_rubblestone', 'smooth_stone', 'Fully covered surface; pale lime palette and smoother reference family.'),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def asset(kind, key):
    ns, path = key.split(':', 1)
    suffix = 'png' if kind == 'textures' else 'json'
    return f'assets/{ns}/{kind}/{path}.{suffix}'


def read_json(jar, path):
    return json.loads(jar.read(path))


def json_key(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'))


def image(jar, path):
    with Image.open(BytesIO(jar.read(path))) as opened:
        return opened.convert('RGBA')


def pixel_key(im):
    return (im.size, im.tobytes())


def rgb_palette(pictures):
    return {p[:3] for im in pictures for p in im.get_flattened_data() if p[3]}


def shade(rgb):
    return (2126 * rgb[0] + 7152 * rgb[1] + 722 * rgb[2], rgb)


def ramp(src, target):
    source = sorted(src, key=shade)
    dest = sorted(target, key=shade)
    require(source and dest, 'empty color ramp')
    if len(source) == 1:
        return {source[0]: dest[len(dest) // 2]}
    return {rgb: dest[round(i * (len(dest) - 1) / (len(source) - 1))] for i, rgb in enumerate(source)}


def palette_map(source, target, family):
    if family.material == 'mossy_splitstone':
        # The two original families share the exact same five greens.
        green = {c for c in source if c[1] - c[2] >= 30}
        want = {c for c in target if c[1] - c[2] >= 30}
        require(green == want and len(green) == 5, 'unexpected moss colors')
        return {**ramp(source - green, target - want), **{c: c for c in green}}
    return ramp(source, target)


def recolor(im, lut):
    result = Image.new('RGBA', im.size)
    pixels = im.get_flattened_data()
    result.putdata([(*lut.get(p[:3], p[:3]), p[3]) if p[3] else p for p in pixels])
    return result


def verify_png(original, saved, lut):
    require(original.size == saved.size, 'dimensions changed')
    require(original.getchannel('A').tobytes() == saved.getchannel('A').tobytes(), 'alpha changed')
    pairs = zip(original.get_flattened_data(), saved.get_flattened_data(), strict=True)
    require(all(b[:3] == (lut[a[:3]] if a[3] else a[:3]) for a, b in pairs), 'coordinate/LUT mismatch')


def model_refs(node):
    if isinstance(node, dict):
        if 'model' in node:
            yield node['model']
        for value in node.values():
            yield from model_refs(value)
    elif isinstance(node, list):
        for value in node:
            yield from model_refs(value)


@dataclass(frozen=True)
class Template:
    id: str
    state: dict
    model_ref: str
    model: dict
    item: dict

    @classmethod
    def load(cls, jar, key):
        path = key.split(':')[1]
        state = read_json(jar, asset('blockstates', key))
        ref = f'chipped:block/{path}'
        require(set(model_refs(state)) == {ref}, f'Unexpected models on {key}')
        model = read_json(jar, asset('models', ref))
        item = read_json(jar, asset('models', f'chipped:item/{path}'))
        require(item == {'parent': ref}, f'Unexpected item model on {key}')
        parent = model['parent']
        expected = {'minecraft:block/cube_all': {'all'}, 'minecraft:block/cube_column': {'end', 'particle', 'side'}}
        require(parent in expected and set(model) == {'parent', 'textures'}
                and set(model['textures']) == expected[parent], f'Unexpected model on {key}')
        loader = state.get('athena:loader')
        ctm = state.get('ctm_textures', {})
        roles = {None: set(), 'athena:ctm': {'center', 'empty', 'horizontal', 'particle', 'vertical'},
                 'athena:pillar': {'bottom', 'center', 'particle', 'self', 'top'},
                 'athena:giant': {'1', '2', '3', '4', 'particle'}}
        require(loader in roles and set(ctm) == roles[loader], f'Unknown connected roles on {key}')
        require(set(state) == ({'variants'} | ({'ctm_textures', 'athena:loader'} if loader else set())
                               | ({'width', 'height'} if loader == 'athena:giant' else set())),
                f'Unknown blockstate data on {key}')
        return cls(key, state, ref, model, item)

    def textures(self):
        return {*self.model['textures'].values(), *self.state.get('ctm_textures', {}).values()}


def substitute(tree, replacements):
    if isinstance(tree, dict):
        return {k: substitute(v, replacements) for k, v in tree.items()}
    if isinstance(tree, list):
        return [substitute(v, replacements) for v in tree]
    return replacements.get(tree, tree) if isinstance(tree, str) else tree


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')


@dataclass
class Runtime:
    items: set[str]
    blocks: set[str]
    workbenches: set[str]
    matches: dict[str, int]
    slate_result: str

    @classmethod
    def load(cls):
        lines = (HERE / 'runtime.txt').read_text().splitlines()
        require(lines and lines[-1] == 'STONE-DONE', 'Run probe.sh first; runtime audit is not complete')
        def records(label):
            return {line.removeprefix(label) for line in lines if line.startswith(label)}
        matches = {key: int(count) for key, count in (line.split(' count=') for line in records('STONE-MATCH '))}
        slate, = records('STONE-RESULT bloomingnature:slate ')
        require(slate.startswith('stonezone:ch/mason_table count=63 reversible=true '), 'Stone Zone positive control did not match')
        return cls(records('STONE-ITEM '), records('STONE-BLOCK '), records('STONE-WORKBENCH '), matches, slate)


def source_inventory(hearth, runtime):
    states = {p.split('/')[-1][:-5] for p in hearth.namelist()
              if p.startswith(f'assets/{HEARTH}/blockstates/') and p.endswith('.json')
              and ('splitstone' in p or 'rubblestone' in p)}
    require(len(states) == 24, 'unexpected Hearth state inventory')
    native_tags = [(n, read_json(hearth, n)['values']) for n in hearth.namelist()
                   if n.startswith('data/') and '/tags/' in n and n.endswith('.json')]
    result = {}
    for name in sorted(states):
        key = f'{HEARTH}:{name}'
        require(key in runtime.items and key in runtime.blocks, f'{key} missing at runtime')
        require(runtime.matches[key] == 0, f'{key} has workbench coverage; do not generate blindly')
        state = asset('blockstates', key)
        item = asset('models', f'{HEARTH}:item/{name}')
        item_model = read_json(hearth, item)
        refs = set(model_refs(read_json(hearth, state))) | {item_model['parent']}
        model_info = {}
        for ref in sorted(refs):
            full_ref = ref if ':' in ref else f'{HEARTH}:{ref}'
            model_path = asset('models', full_ref)
            model_info[model_path] = read_json(hearth, model_path)
        tags = [p for p, values in native_tags if any((v.get('id') if isinstance(v, dict) else v) == key for v in values)]
        result[key] = {'blockstate': state, 'item_model': item, 'models': model_info,
                       'native_tags': sorted(tags),
                       'native_recipes': sorted(p for p in hearth.namelist() if p.startswith(f'data/{HEARTH}/recipe/{name}')
                                                 and p.endswith('.json') and (
                                                     p.endswith(f'/{name}.json') or
                                                     p.endswith(f'/{name}_from_stonecutting.json') or
                                                     name == 'mossy_splitstone' and p.endswith(('_from_vine.json', '_from_moss_block.json')))),
                       'runtime_workbench_matches': 0}
    return result


def comparison(rows):
    tile = 52
    width, height = 1180, 100 + 6 * 125 + 50
    im = Image.new('RGB', (width, height), '#1b2028')
    d = ImageDraw.Draw(im)
    def label(x, y, text, size, color='#f4f3ee'):
        d.text((x, y), text, fill=color, font=ImageFont.load_default(size))
    label(26, 19, 'Hearth & Timber stone / Chipped 4.0.2', 30)
    label(26, 59, 'Hearth base at left. Each pair compares the exact Chipped reference with the palette-only result.', 17, '#bdc9d6')
    headings = ('Offset bricks', 'Bordered (CTM)', 'Ornate pillar side', 'Ornate pillar end', 'Massive tile #1')
    for i, text in enumerate(headings):
        label(259 + i * 178, 86, text, 15, '#bdc9d6')
    for index, (family, base, examples) in enumerate(rows):
        y = 110 + index * 125
        d.rectangle((15, y, width - 15, y + 114), fill='#252e37')
        label(26, y + 8, family.material.replace('_', ' ').title(), 17)
        label(88, y + 47, 'Hearth base', 13, '#d7e3ef')
        label(88, y + 66, family.reference.replace('_', ' '), 13, '#d7e3ef')
        def tile_at(x, picture):
            up = picture.resize((tile, tile), Image.Resampling.NEAREST)
            im.paste(up, (x, y + 33), up)
        tile_at(26, base)
        for i, (src, dst) in enumerate(examples):
            x = 259 + i * 178
            tile_at(x, src)
            d.line((x + 60, y + 58, x + 72, y + 58), fill='#e0b07c', width=2)
            d.line(((x + 68, y + 54), (x + 72, y + 58), (x + 68, y + 62)), fill='#e0b07c', width=2)
            tile_at(x + 82, dst)
    label(26, height - 33, 'Texture swatches, not runtime renders. CTM = connected textures; all referenced roles are indexed.', 15, '#bdc9d6')
    im.save(HERE / 'comparison.png')


def run(mods):
    lock = json.loads((ROOT / 'pack/lock.json').read_text())
    require(lock['minecraft'] == '1.21.1', 'Wrong Minecraft lock')
    locked = {x['slug']: x for x in lock['files'] if 'server' in x['sides']}
    slugs = ['lets-do-hearth-timber', 'chipped', 'every-compat', 'stone-zone', 'moonlight', 'athena-ctm']
    jars = {}
    indexes = set()
    local = [ROOT / 'pack/packwiz/mods/saltimbocca-chipped-brick-wool.jar']
    for slug, pin in locked.items():
        path = mods / Path(pin['path']).name
        require(path.is_file() and sha512(path.read_bytes()).hexdigest() == pin['hashes']['sha512'], f'JAR does not match lock: {path}')
        with ZipFile(path) as jar:
            indexes.update(jar.namelist())
        if slug in slugs:
            jars[slug] = path
    for path in local:
        if path.is_file():
            with ZipFile(path) as jar:
                indexes.update(jar.namelist())
    runtime = Runtime.load()
    require(not any((x.startswith(('stonezone:', 'everycomp:')) and ('splitstone' in x or 'rubblestone' in x))
                    for x in runtime.items | runtime.blocks), 'Existing compat registrations; audit overlap first')
    with ZipFile(jars['lets-do-hearth-timber']) as hearth, ZipFile(jars['chipped']) as chipped:
        build(lock, locked, slugs, indexes, runtime, hearth, chipped)


def build(lock, locked, slugs, indexes, runtime, hearth, chipped):
    generated = HERE / 'generated'
    if generated.exists():
        shutil.rmtree(generated)
    mason_path = 'data/chipped/recipe/mason_table.json'
    mason = {i.get('tag') for i in read_json(chipped, mason_path)['ingredients']}
    sources = source_inventory(hearth, runtime)
    bases = {f.source for f in FAMILIES}
    native_pixels = {}
    for key in sorted(bases):
        for model in sources[key]['models'].values():
            if model['parent'].removeprefix('minecraft:') == 'block/cube_all':
                ref = model['textures']['all']
                native_pixels.setdefault(pixel_key(image(hearth, asset('textures', ref))), key)
    families, variants, samples = [], [], []
    generated_paths, ids, rendered = {}, set(), {}
    for family in FAMILIES:
        material, group = family.material, family.reference
        source = sources[family.source]
        base_ref = next(iter(source['models'].values()))['textures']['all']
        base_path = asset('textures', base_ref)
        base = image(hearth, base_path)
        require(family.tag in mason, f'{family.tag} not in original Mason recipe')
        tag_path = f'data/chipped/tags/item/{group}.json'
        values = read_json(chipped, tag_path)['values']
        require(values[0].removeprefix('minecraft:') == group and all(v.startswith('chipped:') for v in values[1:]), tag_path)
        templates = [Template.load(chipped, key) for key in values[1:]]
        refs = sorted(set.union(*(t.textures() for t in templates)))
        images = {ref: image(chipped, asset('textures', ref)) for ref in refs}
        lut = palette_map(rgb_palette(images.values()), rgb_palette([base]), family)
        recolored = {ref: recolor(im, lut) for ref, im in images.items()}
        start = len(variants)
        target_group = f'{NS}:{material}'
        for template in templates:
            path = template.id.split(':')[1]
            require(group in path, template.id)
            name = path.replace(group, material, 1)
            key = f'{NS}:{name}'
            require(key not in runtime.blocks | runtime.items | ids, f'Candidate ID collision: {key}')
            ids.add(key)
            out_ref = f'{NS}:block/{name}'
            output = (asset('blockstates', key), asset('models', out_ref), asset('models', f'{NS}:item/{name}'))
            require(indexes.isdisjoint(output), f'JAR asset path collision: {key}')
            source_assets = [asset('blockstates', template.id), asset('models', template.model_ref),
                             asset('models', f'chipped:item/{path}')]
            ctm = template.state.get('ctm_textures', {})
            # Compare the complete render configuration, not just the disconnected face.
            texture_keys = {ref: pixel_key(recolored[ref]) for ref in template.textures()}
            stable_keys = {ref: sha512(repr(k).encode()).hexdigest() for ref, k in texture_keys.items()}
            signature = json_key([substitute(template.state, {template.model_ref: '@block', **stable_keys}),
                                  substitute(template.model, stable_keys)])
            native_duplicate = (not ctm and template.model['parent'] == 'minecraft:block/cube_all'
                                and native_pixels.get(texture_keys[template.model['textures']['all']]))
            candidate = {'source': family.source, 'template': template.id, 'candidate': key,
                         'status': 'generated', 'reason': 'Exact template geometry and every referenced PNG role; no installed workbench match.',
                         'recipe_group': target_group, 'template_assets': source_assets,
                         'parent': template.model['parent'], 'athena': template.state.get('athena:loader'),
                         'roles': {'model': template.model['textures'], 'athena': ctm}}
            if native_duplicate or signature in rendered:
                candidate.update(status='duplicate_skipped', reason='Exact texture and render configuration already represented.',
                                 duplicate_of=native_duplicate or rendered[signature])
                variants.append(candidate)
                continue
            rendered[signature] = key
            remap = {template.model_ref: out_ref}
            texture_records = {}
            for ref in sorted(texture_keys):
                original_path = asset('textures', ref)
                if texture_keys[ref] in generated_paths:
                    dest_ref = generated_paths[texture_keys[ref]]
                else:
                    dest_ref = f"{NS}:block/hearth_stone/{material}/{ref.split('/', 2)[2]}"
                    dest = asset('textures', dest_ref)
                    dest_path = generated / dest
                    require(dest not in indexes and not dest_path.exists(), f'PNG path collision: {dest}')
                    dest_path.parent.mkdir(parents=True, exist_ok=True)
                    recolored[ref].save(dest_path)
                    generated_paths[texture_keys[ref]] = dest_ref
                dest = asset('textures', dest_ref)
                with Image.open(generated / dest) as saved:
                    verify_png(images[ref], saved, lut)
                remap[ref] = dest_ref
                texture_records[ref] = {'input': original_path, 'output': dest, 'size': list(images[ref].size)}
            for resource, obj in zip(output, [template.state, template.model, template.item], strict=True):
                write_json(generated / resource, substitute(obj, remap))
            candidate.update(assets=list(output), textures=texture_records)
            variants.append(candidate)
        selected = [(f'offset_{group}_bricks', 'all'), (f'bordered_{group}', 'center'),
                    (f'ornate_{group}_pillar', 'side'), (f'ornate_{group}_pillar', 'end'),
                    (f'massive_{group}_bricks', '1')]
        by_name = {t.id.split(':')[1]: t for t in templates}
        examples = []
        for name, role in selected:
            t = by_name[name]
            tex = t.model['textures'] | t.state.get('ctm_textures', {})
            ref = tex[role]
            examples.append((images[ref], recolored[ref]))
        samples.append((family, base, examples))
        part = variants[start:]
        members = [x['candidate'] for x in part if x['status'] == 'generated']
        families.append({'source': family.source, 'status': 'generated', 'reason': family.reason,
                         'palette_source': base_path, 'template_tag': family.tag, 'template_tag_path': tag_path,
                         'template_mason_recipe': mason_path, 'template_count': len(part), 'generated_count': len(members),
                         'proposed_group': {'workbench': 'chipped:mason_table', 'recipe_id': target_group,
                                            'type': 'chipped:workbench', 'tag': target_group,
                                            'members': [family.source, *members]},
                         'palette_map': [[list(a), list(b)] for a, b in sorted(lut.items(), key=lambda x: shade(x[0]))]})
    shapes = []
    for key, source in sources.items():
        if key in bases:
            continue
        shapes.append({'source': key, 'template': None, 'candidate': None, 'status': 'blocked',
                       'reason': 'No matching Chipped geometry in the selected Mason reference family. Its tiny_layered_*_slabs is cube_all, not a slab. Do not invent cropped, extruded, or hybrid geometry.',
                       'recipe_group': None, **source})
    files = sorted(p.relative_to(generated).as_posix() for p in generated.rglob('*') if p.is_file())
    manifest_files = {a for v in variants for a in v.get('assets', [])} | {
        a['output'] for v in variants for a in v.get('textures', {}).values()}
    require(set(files) == manifest_files and indexes.isdisjoint(files), 'Generated path/manifest mismatch')
    packed = BytesIO()
    with ZipFile(packed, 'w', compression=ZIP_DEFLATED) as bundle:
        for path in files:
            bundle.write(generated / path, path)
    with ZipFile(packed) as bundle:
        require(bundle.namelist() == files and bundle.testzip() is None, 'Asset bundle path/CRC failure')
        require(len({pixel_key(image(bundle, p)) for p in files if p.endswith('.png')}) == len(generated_paths),
                'Duplicate packaged PNG')
        for variant in variants:
            if variant['status'] != 'generated':
                continue
            state_path, model_path, item_path = variant['assets']
            state, model, item = (read_json(bundle, p) for p in (state_path, model_path, item_path))
            require({asset('models', ref) for ref in model_refs(state)} == {model_path}
                    and asset('models', item['parent']) == model_path, f'Broken model reference on {state_path}')
            refs = {*model['textures'].values(), *state.get('ctm_textures', {}).values()}
            require({asset('textures', ref) for ref in refs} == {x['output'] for x in variant['textures'].values()},
                    f'Broken texture role on {state_path}')
    comparison(samples)
    counts = dict(Counter(v['status'] for v in variants))
    counts.setdefault('duplicate_skipped', 0)
    counts.update({'templates_reviewed': len(variants), 'source_full_blocks': len(bases), 'source_shapes_blocked': len(shapes),
                   'pngs': len(generated_paths), 'texture_role_files_before_dedup': sum(len({ref for v in variants if v['source'] == f.source for ref in v.get('textures', {})}) for f in FAMILIES),
                   'files': len(files),
                   'connected_blocks_generated': sum(v['status'] == 'generated' and bool(v['athena']) for v in variants)})
    write_json(HERE / 'manifest.json', {
        'minecraft': lock['minecraft'], 'fabric_loader': lock['fabric-loader'],
        'jar_pins': [{k: locked[s][k] for k in ('slug', 'version', 'path', 'hashes')} for s in slugs],
        'asset_root': 'generated', 'namespace': NS, 'counts': counts,
        'runtime': {'evidence': 'runtime.txt', 'scope': 'Isolated dedicated server with locked mods, before candidate registration',
                    'all_workbench_recipe_ids': sorted(runtime.workbenches), 'installed_coverage': 'none for all 24 Hearth source IDs',
                    'stone_zone_slate_recipe_control': runtime.slate_result.split(' ', 3)[:3],
                    'client_render': 'not verified', 'candidate_registration': 'not implemented or deployed'},
        'families': families, 'source_inventory': sources, 'blocked_shapes': shapes, 'variants': variants})
    print(json.dumps(counts, sort_keys=True))


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('mods', type=Path, help='Exact bootstrapped snapshot run/mods directory (read-only)')
    run(args.parse_args().mods)
