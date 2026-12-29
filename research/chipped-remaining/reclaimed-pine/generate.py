#!/usr/bin/env python3
"""Build and check research-only reclaimed-pine assets from lock-verified local JARs."""

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
from dataclasses import dataclass
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
NS = 'saltimbocca_chipped_reclaimed_pine'
FAMILIES = ('planks', 'door', 'trapdoor')
WORKBENCH = 'data/chipped/recipe/carpenters_table.json'
SLUGS = ('lets-do-meadow', 'chipped', 'every-compat', 'stone-zone')
COLLISION = re.compile(r'^assets/([^/]+)/blockstates/([^/]+)\.json$')
RGB = tuple[int, int, int]
JsonObject = dict  # Raw ZIP JSON at the serialization boundary.


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def load(jar, path):
    return json.loads(jar.read(path))


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode()


def path_for(resource, folder, ext):
    ns, name = resource.split(':')
    return f'assets/{ns}/{folder}/{name}.{ext}'


def source_id(group):
    return f'meadow:reclaimed_pine_{group}'


def png(payload):
    with Image.open(BytesIO(payload)) as image:
        require(image.format == 'PNG' and getattr(image, 'n_frames', 1) == 1, 'Expected one PNG frame')
        return image.convert('RGBA')


def png_bytes(image):
    out = BytesIO()
    image.save(out, format='PNG', compress_level=9)
    return out.getvalue()


def pixels(image):
    return image.get_flattened_data()


def shade(rgb):
    r, g, b = rgb
    return (2126*r + 7152*g + 722*b, rgb)


def rgbhex(rgb):
    return '#' + bytes(rgb).hex()


def tags(jar):
    result = defaultdict(list)
    for path in sorted(jar.namelist()):
        if re.fullmatch(r'data/[^/]+/tags/(block|item)/.+\.json', path):
            for entry in load(jar, path)['values']:
                value = entry['id'] if isinstance(entry, dict) else entry
                if not value.startswith('#'):
                    result[value if ':' in value else 'minecraft:' + value].append(path)
    return result


@dataclass(frozen=True)
class Model:
    source: str
    data: JsonObject


@dataclass(frozen=True)
class Block:
    id: str
    state: JsonObject
    models: tuple[Model, ...]

    @property
    def state_path(self):
        return path_for(self.id, 'blockstates', 'json')

    def roles(self):
        refs = defaultdict(list)
        for model in self.models:
            for role, tex in model.data.get('textures', {}).items():
                refs[tex].append(f'{model.source}#{role}')
        for role, tex in self.state.get('ctm_textures', {}).items():
            refs[tex].append(f'blockstate.ctm_textures.{role}')
        return dict(sorted(refs.items()))


def get_block(jar, block_id):
    state = load(jar, path_for(block_id, 'blockstates', 'json'))
    require(not set(state) - {'variants', 'athena:loader', 'ctm_textures'}, block_id)
    require(set(state.get('ctm_textures', ())) == (
        {'center', 'empty', 'horizontal', 'particle', 'vertical'} if 'athena:loader' in state else set()), block_id)
    require(state.get('athena:loader', 'athena:ctm') == 'athena:ctm', block_id)
    ns, name = block_id.split(':')
    item = f'{ns}:item/{name}'
    refs = {model['model'] for value in state['variants'].values()
            for model in (value if isinstance(value, list) else [value])}
    models = tuple(Model(ref, load(jar, path_for(ref, 'models', 'json'))) for ref in sorted(refs | {item}))
    for model in models:
        require(not set(model.data) - {'parent', 'textures'}, model.source)
        require(model.data['parent'].startswith('minecraft:') or model.data['parent'] in refs, model.source)
    return Block(block_id, state, models)


def find_slots(chipped):
    recipe = load(chipped, WORKBENCH)
    slots = {group: defaultdict(dict) for group in FAMILIES}
    for entry in recipe['ingredients']:
        tag = entry['tag']
        ns, base = tag.split(':')
        group = base.rsplit('_', 1)[-1]
        if group not in slots:
            continue
        require(ns == 'chipped', tag)
        wood = base.removesuffix('_' + group)
        path = f'data/chipped/tags/item/{base}.json'
        values = load(chipped, path)['values']
        require(values[0] in (base, 'minecraft:' + base), path)
        for ref in values[1:]:
            require(ref.startswith('chipped:') and ref.count(base) == 1, ref)
            slot = ref.split(':')[1].replace(base, '{material}')
            require(wood not in slots[group][slot], ref)
            slots[group][slot][wood] = ref
    for group, group_slots in slots.items():
        from_tags = {ref for refs in group_slots.values() for ref in refs.values()}
        from_states = {'chipped:' + match[2] for p in chipped.namelist()
                       if (match := COLLISION.fullmatch(p)) and match[1] == 'chipped'
                       and re.search(rf'_{group}(?:_|$)', match[2])}
        require(from_states == from_tags, f'{group}: states/tag mismatch {from_states ^ from_tags}')
    return slots


def target_ramp(meadow, bases, group):
    # The source material's neutral metal pixels are not wood palette anchors.
    return sorted({pixel[:3] for tex in bases[group].roles()
                   for pixel in pixels(png(meadow.read(path_for(tex, 'textures', 'png'))))
                   if pixel[3] and pixel[0] > pixel[1] > pixel[2]}, key=shade)


def select_colors(anchors, count, protected):
    anchors = [color for color in anchors if color not in protected]
    if count <= len(anchors):
        source = anchors
    else:
        # Dense piecewise-linear path through the target colors. Used only when
        # the template has more distinct wood shades than literal base colors.
        source = sorted({tuple(round(a + (b-a)*t/256) for a, b in zip(left, right, strict=True))
                         for left, right in zip(anchors, anchors[1:]) for t in range(257)} - protected,
                        key=shade)
    require(0 < count <= len(source), f'Cannot preserve {count} wood RGB classes with target ramp')
    return [source[round(i * (len(source) - 1) / (count - 1))] for i in range(count)] if count > 1 else [source[len(source)//2]]


@dataclass(frozen=True)
class Texture:
    id: str
    path: str
    roles: tuple[str, ...]
    image: Image.Image
    protected_mask: str | None


def textures_for(chipped, compat, block, group):
    result = []
    for texture, roles in block.roles().items():
        path = path_for(texture, 'textures', 'png')
        require(path + '.mcmeta' not in chipped.namelist(), f'Unexpected animation or metadata: {path}')
        image = png(chipped.read(path))
        require(image.size == (16, 16), path)
        mask = None
        if group != 'planks':
            folder = 'item/ch/doors' if '/item/' in path else 'block/ch/' + group + 's'
            candidate = f'assets/everycomp/textures/{folder}/{Path(path).stem}_m.png'
            if candidate in compat.namelist():
                mask = candidate
        result.append(Texture(texture, path, tuple(roles), image, mask))
    ctm = set(block.state.get('ctm_textures', {}).values())
    if ctm:
        template_root = next(tex.rsplit('/', 1)[0] + '/' for tex in ctm if '/ctm/' in tex)
        png_paths = {path_for(tex, 'textures', 'png') for tex in ctm if '/ctm/' in tex}
        jar_root = path_for(template_root, 'textures', 'png').removesuffix('.png')
        require({p for p in chipped.namelist() if p.startswith(jar_root) and p.endswith('.png')} == png_paths,
                f'CTM asset inventory mismatch: {block.id}')
    return result


def color_map(textures, compat, anchors):
    protected, wood = set(), set()
    for texture in textures:
        source = pixels(texture.image)
        if texture.protected_mask:
            mask = png(compat.read(texture.protected_mask))
            require(mask.size == texture.image.size, texture.protected_mask)
            require(all(mark[3] in (0, 255) for mark in pixels(mask)), texture.protected_mask)
            for pixel, mark in zip(source, pixels(mask), strict=True):
                if pixel[3]:
                    (protected if mark[3] else wood).add(pixel[:3])
        else:
            wood.update(pixel[:3] for pixel in source if pixel[3])
    nonmixed_wood = sorted(wood - protected, key=shade)
    destination = select_colors(anchors, len(nonmixed_wood), protected)
    mapping = dict(zip(nonmixed_wood, destination, strict=True)) | {rgb: rgb for rgb in protected}
    require(len(set(mapping.values())) == len(mapping), 'Visible source RGB classes collapsed')
    return mapping, wood & protected, any(rgb not in anchors for rgb in destination)


def recolor(image, mapping):
    result = Image.new('RGBA', image.size)
    result.putdata([(*mapping[value[:3]], value[3]) if value[3] else value for value in pixels(image)])
    return result


def validate_pixels(source, packed, mapping):
    result = png(packed)
    require(source.size == result.size and source.getchannel('A').tobytes() == result.getchannel('A').tobytes(),
            'Dimensions or alpha changed')
    inverse = {out: before for before, out in mapping.items()}
    round_trip = [(*inverse[value[:3]], value[3]) if value[3] else value for value in pixels(result)]
    require(round_trip == list(pixels(source)), 'Coordinate, hidden RGB or color-class change detected')
    require(any(a != b for a, b in zip(pixels(source), pixels(result), strict=True)), 'No-op texture')
    return result


def replace_refs(value, references):
    if isinstance(value, dict):
        return {key: replace_refs(item, references) for key, item in value.items()}
    if isinstance(value, list):
        return [replace_refs(item, references) for item in value]
    return references.get(value, value) if isinstance(value, str) else value


def put(files, path, payload, existing):
    require(path.startswith(f'assets/{NS}/') and path not in files and path not in existing, path)
    files[path] = payload


def candidate(chipped, compat, block, slot, group, refs, anchors, tags_by_id, files, existing, fingerprints):
    output = slot.format(material=f'reclaimed_pine_{group}')
    output_id = f'{NS}:{output}'
    template = block.id.split(':')[1]
    base = next(wood + '_' + group for wood, ref in refs.items() if ref == block.id)
    textures = textures_for(chipped, compat, block, group)
    mapping, mixed, interpolated = color_map(textures, compat, anchors)
    relabel = {r.id: r.id.replace('chipped:', NS + ':', 1).replace(base, 'reclaimed_pine_' + group)
               for r in textures}
    for model in block.models:
        require(template in model.source, model.source)
        relabel[model.source] = model.source.replace('chipped:', NS + ':', 1).replace(template, output)
    require(len(set(relabel.values())) == len(relabel), f'Resource rename collision: {output}')
    out_state = path_for(output_id, 'blockstates', 'json')
    put(files, out_state, encode(replace_refs(block.state, relabel)), existing)
    model_index, tex_index = [], []
    for model in block.models:
        out_model = path_for(relabel[model.source], 'models', 'json')
        data = replace_refs(model.data, relabel)
        put(files, out_model, encode(data), existing)
        model_index.append({'template': path_for(model.source, 'models', 'json'), 'output': out_model,
                            'parent': model.data['parent'], 'texture_bindings': data.get('textures', {})})
    full_signature = []
    for r in textures:
        out_tex = path_for(relabel[r.id], 'textures', 'png')
        payload = png_bytes(recolor(r.image, mapping))
        decoded = validate_pixels(r.image, payload, mapping)
        put(files, out_tex, payload, existing)
        sig = hashlib.sha256(decoded.tobytes()).hexdigest()
        full_signature.append((out_tex.replace(output, '@'), sig))
        original = hashlib.sha256(r.image.tobytes()).hexdigest()
        fingerprints[sig].append((out_tex, original))
        entry = {'template': r.path, 'output': out_tex, 'roles': r.roles, 'size': r.image.size,
                 'rgba_sha256': sig, 'template_rgba_sha256': original}
        if r.protected_mask:
            entry['everycompat_protected_mask'] = r.protected_mask
        tex_index.append(entry)
    return {
        'source_mod': 'meadow', 'source_block_id': source_id(group), 'template_block_id': block.id,
        'candidate_output_id': output_id, 'status': 'generated_assets',
        'reason': 'Exact Chipped state/model/texture graph; recolored in place; no registry code included.',
        'template_ids_for_slot': sorted(refs.values()), 'pattern_slot': slot,
        'template_tag_paths': tags_by_id[block.id], 'workbench_recipe': 'chipped:carpenters_table',
        'proposed_separate_group_tag': f'{NS}:reclaimed_pine_{group}',
        'template_blockstate': block.state_path, 'output_blockstate': out_state,
        'connected_loader': block.state.get('athena:loader'), 'models': model_index, 'textures': tex_index,
        'uses_interpolated_shades': interpolated, 'mixed_mask_rgb_left_unchanged': sorted(map(rgbhex, mixed)),
        'visible_rgb_map': {rgbhex(a): rgbhex(b) for a, b in sorted(mapping.items())},
    }, tuple(sig for _, sig in sorted(full_signature))


def comparison(chipped, meadow, candidates, files):
    index = {v['candidate_output_id'].split(':')[1]: v for v in candidates}
    specs = [
        ('Herringbone planks', 'herringbone_reclaimed_pine_planks', 'all', 'block/reclaimed_pine_planks'),
        ('Fine mosaic (bamboo slot)', 'reclaimed_pine_planks_fine_mosaic', 'all', 'block/reclaimed_pine_planks'),
        ('Crated planks: CTM center', 'crated_reclaimed_pine_planks', 'ctm_textures.center', 'block/reclaimed_pine_planks'),
        ('Overgrown door: upper', 'overgrown_reclaimed_pine_door', 'top', 'block/reclaimed_pine_door_top'),
        ('Overgrown door: lower', 'overgrown_reclaimed_pine_door', 'bottom', 'block/reclaimed_pine_door_bottom'),
        ('Overgrown door: item', 'overgrown_reclaimed_pine_door', 'layer0', 'item/reclaimed_pine_door'),
        ('Leafy trapdoor', 'leafy_reclaimed_pine_trapdoor', 'texture', 'block/reclaimed_pine_trapdoor'),
        ('Iron-barred trapdoor', 'iron_barred_reclaimed_pine_trapdoor', 'texture', 'block/reclaimed_pine_trapdoor'),
    ]
    # Rows are 80px tall; build at 4x sprite scale on an explicit checkerboard.
    board = Image.new('RGB', (726, 90 + 80*len(specs)), '#1e1a18')
    draw = ImageDraw.Draw(board)
    title, label = ImageFont.load_default(size=24), ImageFont.load_default(size=15)
    draw.text((20, 12), 'Meadow reclaimed pine / Chipped patterns', font=title, fill='#fff0d9')
    draw.text((20, 47), 'Texture pixels shown at 4x. Checkerboard indicates transparency.', font=label, fill='#cbb7a2')
    for x, text in zip((306, 445, 586), ('Meadow base', 'Chipped reference', 'Recolored result'), strict=True):
        draw.text((x, 68), text, font=label, fill='#f1d39c')
    for row, (caption, name, role, base) in enumerate(specs):
        y = 90 + row*80
        if row % 2 == 0:
            draw.rectangle((0, y, 725, y + 79), fill='#27201c')
        draw.text((20, y + 30), caption, font=label, fill='#fff0d9')
        texture, = (r for r in index[name]['textures'] if any(s.endswith(('#' + role, '.' + role)) for s in r['roles']))
        images = (png(meadow.read(path_for('meadow:' + base, 'textures', 'png'))),
                  png(chipped.read(texture['template'])), png(files[texture['output']]))
        for x, image in zip((316, 456, 596), images, strict=True):
            for iy in range(8):
                for ix in range(8):
                    color = '#6f615a' if (ix + iy) % 2 else '#4c423d'
                    draw.rectangle((x+ix*8, y+7+iy*8, x+ix*8+7, y+14+iy*8), fill=color)
            enlarged = image.resize((64, 64), Image.Resampling.NEAREST)
            board.paste(enlarged, (x, y+7), enlarged)
    return png_bytes(board)


def existing_paths(jars_dir, locks):
    # Asset IDs from all locked server input JARs (hash-checked); also inspect
    # any installed lock-listed client JARs. Runtime probe checks registry IDs.
    existing = set()
    count = 0
    for entry in locks:
        path = jars_dir / Path(entry['path']).name
        if not path.exists():
            require('server' not in entry['sides'], f'Missing locked server file: {path}')
            continue
        with path.open('rb') as file:
            observed = hashlib.file_digest(file, 'sha512').hexdigest()
        require(observed == entry['hashes']['sha512'], f'Lock mismatch: {path}')
        if path.suffix == '.jar':
            with ZipFile(path) as jar:
                existing.update(p for p in jar.namelist() if p.startswith(f'assets/{NS}/'))
            count += 1
    # Check first-party sources and agnostic JARs not in the upstream lock.
    existing.update(p.as_posix().split('/assets/', 1)[-1] for p in (ROOT / 'pack').glob(f'**/assets/{NS}/**/*') if p.is_file())
    for jar_path in (ROOT / 'pack/packwiz/mods').glob('*.jar'):
        with ZipFile(jar_path) as jar:
            existing.update(p for p in jar.namelist() if p.startswith(f'assets/{NS}/'))
    require(not existing, f'Candidate namespace already used: {sorted(existing)}')
    return existing, count


def zip_assets(files):
    buffer = BytesIO()
    with ZipFile(buffer, 'w', compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for path, payload in sorted(files.items()):
            entry = ZipInfo(path)
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, payload, compress_type=ZIP_DEFLATED, compresslevel=9)
    result = buffer.getvalue()
    with ZipFile(BytesIO(result)) as archive:
        require(archive.testzip() is None and len(archive.namelist()) == len(set(archive.namelist())), 'Bad ZIP entries')
        require({p: archive.read(p) for p in archive.namelist()} == files, 'Packaged files diverge')
    return result


def verify_refs(files):
    for path, payload in files.items():
        if not path.endswith('.json'):
            continue
        data = json.loads(payload)
        if '/blockstates/' in path:
            models = {part['model'] for value in data['variants'].values()
                      for part in (value if isinstance(value, list) else [value])}
            textures = data.get('ctm_textures', {}).values()
        else:
            models = [data['parent']]
            textures = data.get('textures', {}).values()
        for ref in models:
            require(ref.startswith('minecraft:') or path_for(ref, 'models', 'json') in files, f'Bad model ref: {path} -> {ref}')
        for ref in textures:
            require(path_for(ref, 'textures', 'png') in files, f'Bad texture ref: {path} -> {ref}')


def audit(jars_dir):
    lock = json.loads((ROOT / 'pack/lock.json').read_text())
    require(lock['minecraft'] == '1.21.1', 'Minecraft pin changed')
    locked = {entry['slug']: entry for entry in lock['files'] if entry.get('slug') in SLUGS}
    require(set(locked) == set(SLUGS) and locked['chipped']['version'] == '4.0.2', 'Mod pin changed')
    existing, jar_count = existing_paths(jars_dir, lock['files'])
    with ExitStack() as stack:
        meadow, chipped, compat, stone = (stack.enter_context(ZipFile(jars_dir / Path(locked[s]['path']).name)) for s in SLUGS)
        source_tags, template_tags = tags(meadow), tags(chipped)
        sources = {match[2].removeprefix('reclaimed_pine_') for p in meadow.namelist()
                   if (match := COLLISION.fullmatch(p)) and match[1] == 'meadow' and 'reclaimed' in match[2]}
        require(sources == set(FAMILIES) | {'slab', 'stairs'}, sources)
        bases = {group: get_block(meadow, source_id(group)) for group in sources}
        ramps = {group: target_ramp(meadow, bases, group) for group in FAMILIES}
        slots = find_slots(chipped)
        files, results = {}, []
        fingerprints = defaultdict(list)
        signatures = defaultdict(list)
        for group, patterns in slots.items():
            default_order = ('birch', 'mangrove', 'bamboo') if group == 'planks' else ('oak', 'spruce')
            for slot, ids in sorted(patterns.items()):
                # Birch's natural fallback becomes pixel-identical to ringed
                # mangrove under an exact ramp swap. Use the genuine spruce
                # natural variant rather than editing either pattern.
                order = ('spruce',) if group == 'planks' and slot == 'natural_{material}' else default_order
                original = next(ids[wood] for wood in order if wood in ids)
                block = get_block(chipped, original)
                row, signature = candidate(chipped, compat, block, slot, group, ids, ramps[group], template_tags,
                                           files, existing, fingerprints)
                results.append(row)
                signatures[(group, signature)].append(row['candidate_output_id'])
        for group in ('slab', 'stairs'):
            results.append({'source_mod': 'meadow', 'source_block_id': source_id(group), 'template_block_id': None,
                            'candidate_output_id': None, 'status': 'blocked_no_exact_chipped_counterpart',
                            'reason': 'No matching Chipped wooden shape or Carpenter group. Tiny-layered slab names are full cubes.',
                            'textures': [], 'models': [], 'workbench_recipe': None})
        ids = [row['candidate_output_id'] for row in results if row['candidate_output_id']]
        require(len(ids) == len(set(ids)), 'Duplicate candidate ID')
        require(not any(len(rows) > 1 for rows in signatures.values()),
                f'Duplicate result block: {[rows for rows in signatures.values() if len(rows) > 1]}')
        # Keep intentional template raster reuse at the original role paths.
        duplicates = [{'outputs': [p for p, _ in rows], 'distinct_template_rasters': len({h for _, h in rows})}
                      for _, rows in sorted(fingerprints.items()) if len(rows) > 1]
        require(all(row['distinct_template_rasters'] == 1 for row in duplicates), f'New raster duplicate: {duplicates}')
        verify_refs(files)
        cov = (HERE / 'runtime-evidence.txt').read_text().splitlines()
        require('RECLAIMED DONE' in cov and 'RECLAIMED existing=[]' in cov, 'Runtime namespace probe failed')
        source_line = 'RECLAIMED sources=[' + ', '.join(sorted(map(source_id, sources))) + ']'
        require(source_line in cov, 'Asset and runtime source inventories disagree')
        require(all(f'RECLAIMED workbench={source_id(group)} outputs=[]' in cov for group in sources), 'Runtime outputs changed')
        source_index = []
        for group, block in sorted(bases.items()):
            recipe_name = 'slabs' if group == 'slab' else group
            cut = f'data/meadow/recipe/wood_cutter/reclaimed_pine/reclaimed_pine_{recipe_name}_woodcutter.json'
            require(load(meadow, cut)['outputItem']['id'] == block.id, cut)
            source_index.append({'source_mod': 'meadow', 'block_id': block.id, 'state': block.state_path,
                                 'models': [{'source': path_for(m.source, 'models', 'json'), 'parent': m.data['parent']}
                                            for m in block.models],
                                 'textures_and_roles': {path_for(tex, 'textures', 'png'): role for tex, role in block.roles().items()},
                                 'tags': source_tags[block.id], 'woodcutter_recipe': cut,
                                 'wood_palette_anchors': list(map(rgbhex, ramps.get(group, ()))),
                                 'stock_carpenter_outputs': 0})
        shape_states = sorted(p for p in chipped.namelist() if p.startswith('assets/chipped/blockstates/')
                              and re.search(r'(?:^|_)(?:stairs?|slabs?)(?:_|\.)', p))
        for path in shape_states:
            require(Path(path).name.startswith('tiny_layered_') and '_slabs.' in path, path)
            state = load(chipped, path)
            model = state['variants']['']['model']
            require(load(chipped, path_for(model, 'models', 'json'))['parent'] == 'minecraft:block/cube_all', path)
        manifest = {
            'minecraft': '1.21.1', 'loader': 'Fabric', 'candidate_namespace': NS,
            'locked_inputs': [locked[s] for s in SLUGS], 'workbench_template_ingredients': WORKBENCH,
            'workbench_integration': 'Proposal only: separate reclaimed material + shape item tags, not vanilla Chipped wood groups.',
            'asset_root': 'generated/', 'assets_zip': 'assets.zip',
            'sources': source_index, 'runtime_evidence': 'runtime-evidence.txt',
            'excluded_non_source': {'reclaimed_pine_log_or_wood': 'No matching Meadow registered block or blockstate.'},
            'slab_name_matches_all_cube_all': shape_states,
            'candidates': results,
            'verification': {'locked_jars_scanned_for_namespace': jar_count,
                             'existing_candidate_ids': [], 'duplicate_complete_variants': [],
                             'identical_decoded_texture_groups': duplicates,
                             'generated_client_runtime': 'not-tested/not-registered'},
            'totals': {'source_blocks': len(sources), 'blocked_source_blocks': 2, 'generated_candidate_blocks': len(ids),
                       'candidates_per_group': {group: len(patterns) for group, patterns in slots.items()},
                       'connected_blocks': sum(bool(row.get('connected_loader')) for row in results),
                       'pngs': sum(path.endswith('.png') for path in files), 'asset_files': len(files),
                       'interpolated_candidate_blocks': sum(row.get('uses_interpolated_shades', False) for row in results),
                       'asset_extensions': dict(sorted(Counter(Path(path).suffix for path in files).items()))},
        }
        require(not any('reclaimed_pine' in p for jar in (chipped, compat, stone) for p in jar.namelist()),
                'Unexpected static existing reclaimed asset')
        outputs = {'manifest.json': encode(manifest), 'assets.zip': zip_assets(files),
                   'comparison.png': comparison(chipped, meadow, [r for r in results if r['candidate_output_id']], files)}
        return outputs | {'generated/' + p: b for p, b in files.items()}, manifest['totals']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jars', type=Path, required=True, help='Directory with original lock-named JAR files')
    parser.add_argument('--check', action='store_true', help='Verify every on-disk output without writing')
    args = parser.parse_args()
    files, totals = audit(args.jars)
    observed = {p.relative_to(HERE).as_posix() for p in (HERE / 'generated').rglob('*') if p.is_file()}
    require(not observed - files.keys(), f'Unexpected generated paths: {observed - files.keys()}')
    for name, payload in files.items():
        path = HERE / name
        if args.check:
            require(path.read_bytes() == payload, f'On-disk output differs: {name}')
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
    print(json.dumps(totals, sort_keys=True))


if __name__ == '__main__':
    main()
