#!/usr/bin/env python3
"""Research-only roof texture audit. Run with Python 3.11+ and Pillow 12.3.0."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from functools import lru_cache
from hashlib import sha256, sha512
from io import BytesIO
import json
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[2]
HT = 'hearth_and_timber'
OUT = 'saltimbocca_chipped_roofs'
CORE = ('lets-do-hearth-timber', 'chipped', 'every-compat', 'stone-zone')
WOOD = {
    'shavings': ('oak_planks_shavings', 'Short, beveled wooden pieces in staggered courses.'),
    'brick_bond': ('brick_bond_oak_planks', 'Bounded wooden pieces in alternating running-bond courses.'),
    'bricky': ('bricky_oak_planks', 'Offset rows of individually shaded wooden pieces.'),
    'tiled': ('tiled_oak_planks', 'Repeated grid of individually lit wooden panels, usable as flat roof tiles.'),
}
CERAMIC = {
    'scales': ('stone_scales', 'Offset scalloped/scale units, suitable as a roof-tile silhouette.'),
    'mini_tiles': ('stone_mini_tiles', 'A four-by-four grid of small bevel-edged units.'),
    'flat_tiles': ('flat_stone_tiles', 'Staggered shallow rectangular courses.'),
    'cracked_flat_tiles': ('cracked_flat_stone_tiles', 'Staggered flat courses with actual crack pixels.'),
    'ceramic_tiles': ('terracotta_tiles', 'Four separately bevelled square ceramic tiles.'),
    'crossed_ceramic': ('crossed_terracotta', 'Horizontal ceramic courses with cross joints.'),
    'cut_ceramic': ('cut_terracotta', 'Alternating short and long raised ceramic units.'),
    'layered_ceramic': ('layered_terracotta', 'Alternating joints and overlaid horizontal lips.'),
    'bonded_ceramic': ('terracotta_bricks', 'Alternate courses of rectangular ceramic units.'),
}
PATCH = {
    'checkered': ('checkered_bricks_tiles', 'Four alternating light and dark tiles with explicit seams.'),
    'borderless_checkered': ('checkered_borderless_bricks_tiles', 'Alternating light and dark tiles without the mortar lines.'),
}
REJECTED = {
    'oak_planks_mosaic': 'A framed/basket subdivision assembled from narrow plank strips rather than separately lapped roof units.',
    'basket_woven_oak_planks': 'Alternating narrow wood strips read as woven flooring, not separated roofing pieces.',
    'herringbone_oak_planks': 'Interlocking diagonal parquet; no independent shingle courses or panel grid.',
    'shifted_oak_planks': 'Interlocking jogged plank field rather than independently bounded roofing pieces.',
    'wickered_oak_planks': 'Interwoven strips with small square holes; not a repeat of separately beveled roofing pieces.',
    'terracotta_tile': 'One mostly unjointed tile the size of a whole block; no repeating interior roofing units.',
    'terracotta_column': 'Pillar loader and distinct side/end paths; cannot match the existing uniformly textured shingle models.',
    'tiny_layered_stone_slabs': 'A vertical masonry face on a cube_all block, not a roof slab or stair reference despite its ID.',
    'bamboo_dried_kelp_block': 'Segmented leafy bundle, not wheat fibre and cut-end roles for thatch.',
}
CTM = {
    'overlapping_tiles': ('overlapping_stone_tiles', 'terracotta_shingles'),
    'overlapping_brick_tiles': ('overlapping_bricks_tiles', 'terracotta_shingles'),
    'small_ceramic_tiles': ('small_terracotta_tiles', 'terracotta_shingles'),
    'curled_ceramic_tiles': ('curled_terracotta', 'terracotta_shingles'),
    'hex_ceramic_tiles': ('hexagonical_terracotta', 'terracotta_shingles'),
}


@dataclass(frozen=True)
class Family:
    full: str
    slab: str
    stairs: str
    material: str
    alias: str | None = None


@dataclass(frozen=True)
class Texture:
    role: str
    reference: str
    target_palette: str
    packaged_path: str
    size: tuple[int, int]
    rgb_map: dict[str, str]
    pixel_sha256: str
    png_sha256: str


def json_dump(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def asset(kind: str, identifier: str, extension: str = '.json') -> str:
    namespace, name = identifier.split(':', 1)
    return f'assets/{namespace}/{kind}/{name}{extension}'


def models(z: ZipFile, identifier: str, item: bool = False) -> dict[str, Any]:
    if item:
        path = asset('models/item', identifier)
        return {'path': path, **json.loads(z.read(path))}
    path = asset('blockstates', identifier)
    state = json.loads(z.read(path))
    assert 'multipart' not in state
    refs = {v['model'] for setting in state['variants'].values()
            for v in (setting if isinstance(setting, list) else [setting])}
    model_paths = (asset('models', ref) for ref in sorted(refs))
    return {'blockstate_path': path, 'blockstate': state,
            'models': {p: json.loads(z.read(p)) for p in model_paths}}


def shape_models(index: dict[str, Any]) -> list[dict[str, Any]]:
    return list(index['models'].values())


def texture_path(ref: str) -> str:
    return asset('textures', ref, '.png')


def recipes(z: ZipFile) -> dict[str, dict[str, Any]]:
    result = defaultdict(dict)
    for p in sorted(z.namelist()):
        if p.startswith(f'data/{HT}/recipe/') and p.endswith('.json'):
            data = json.loads(z.read(p))
            output = data.get('result')
            if isinstance(output, dict) and 'id' in output:
                result[output['id']][p] = data
    return result


def members(z: ZipFile, kind: str) -> dict[str, list[str]]:
    result = defaultdict(list)
    for p in sorted(z.namelist()):
        parts = p.split('/')
        if len(parts) < 5 or parts[0] != 'data' or parts[2] != 'tags' or parts[3] != kind or not p.endswith('.json'):
            continue
        for v in json.loads(z.read(p)).get('values', []):
            key = v if isinstance(v, str) else v['id']
            if not key.startswith('#'):
                result[key if ':' in key else f'minecraft:{key}'].append(f"#{parts[1]}:{'/'.join(parts[4:])[:-5]}")
    return result


def image(z: ZipFile, path: str) -> Image.Image:
    with Image.open(BytesIO(z.read(path))) as im:
        assert not getattr(im, 'is_animated', False)
        return im.convert('RGBA')


def color_key(rgb: tuple[int, int, int]) -> tuple[int, tuple[int, int, int]]:
    r, g, b = rgb
    return (2126 * r + 7152 * g + 722 * b, rgb)


def recolor(src: Image.Image, base: Image.Image) -> tuple[Image.Image, dict]:
    assert src.size == base.size == (16, 16)
    source = sorted({p[:3] for p in src.get_flattened_data() if p[3]}, key=color_key)
    palette = sorted({p[:3] for p in base.get_flattened_data() if p[3]}, key=color_key)
    assert len(source) > 1 and len(palette) > 1
    den = len(source) - 1
    mapping = {p: palette[(2 * i * (len(palette) - 1) + den) // (2 * den)]
               for i, p in enumerate(source)}
    out_data = [(*mapping[p[:3]], p[3]) if p[3] else p for p in src.get_flattened_data()]
    out = Image.frombytes('RGBA', src.size, bytes(v for p in out_data for v in p))
    assert out.getchannel('A').tobytes() == src.getchannel('A').tobytes()
    return out, mapping


def color_hex(rgb: tuple[int, int, int]) -> str:
    return '#' + bytes(rgb).hex()


def variants(family: Family, selection: str) -> dict[str, str]:
    return {kind: f'{OUT}:{selection}_{getattr(family, kind)}' for kind in ('full', 'slab', 'stairs')}


def preview(rows: list[tuple[str, Image.Image, Image.Image, Image.Image | None]]) -> Image.Image:
    w, h = 730, 124
    sheet = Image.new('RGB', (w, 62 + h * len(rows)), '#202732')
    draw = ImageDraw.Draw(sheet)
    draw.text((19, 12), 'HEARTH & TIMBER / CHIPPED ROOF TEXTURE AUDIT', fill='#ffffff', font_size=19)
    for col, title in enumerate(('Original roof palette', 'Chipped 4.0.2 pattern', 'Palette-only result')):
        draw.text((21 + col * 238, 39), title, fill='#a9c3df', font_size=14)
    for i, (label, base, template, output) in enumerate(rows):
        y = 62 + i * h
        draw.rectangle((12, y, w - 12, y + h - 6), fill='#293342' if i % 2 == 0 else '#242f3f')
        draw.text((21, y + 6), label, fill='white', font_size=14)
        for col, im in enumerate((base, template, output)):
            x = 63 + col * 238
            if im is None:
                draw.text((x - 18, y + 52), 'BLOCKED / no PNG', fill='#ffbd94', font_size=15)
            else:
                large = im.resize((80, 80), Image.Resampling.NEAREST)
                sheet.paste(large, (x, y + 30), large)
    return sheet


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', type=Path, help='Snapshot run directory containing mods/ and optionally probe.log')
    parser.add_argument('--verify', action='store_true', help='Read-only recheck of existing delivered files')
    args = parser.parse_args()
    snapshot = args.snapshot or (Path(Path('/tmp/salt-everycompat-test-dir').read_text().strip()) / 'run')
    lock = json.loads((REPO / 'pack/lock.json').read_text())
    assert lock['minecraft'] == '1.21.1'
    selected = {entry['slug']: entry for entry in lock['files'] if entry['slug'] in CORE}
    archives = {}
    for slug, entry in selected.items():
        p = snapshot / entry['path']
        with p.open('rb') as stream:
            assert sha512(stream.read()).hexdigest() == entry['hashes']['sha512'], p
        archives[slug] = ZipFile(p)
    hearth, chip, wood_good, stone_zone = (archives[k] for k in CORE)
    family_index: dict[str, Family] = {}
    source_ids = {p.rsplit('/', 1)[-1][:-5] for p in hearth.namelist()
                  if p.startswith(f'assets/{HT}/blockstates/') and p.endswith('.json')}
    for full in sorted(source_ids):
        if full.endswith('_shingles'):
            root = full[:-len('_shingles')]
            material = {'patchwork': 'patchwork', 'terracotta': 'terracotta'}.get(root, 'wood')
            family_index[full] = Family(full, root + '_shingle_slab', root + '_shingle_stairs', material)
        if full.endswith('thatch'):
            family_index[full] = Family(full, full + '_slab', full + '_stairs', 'thatch',
                                        full.removeprefix('waxed_') if full.startswith('waxed_') else None)
    assert len(family_index) == 34
    assert {n for f in family_index.values() for n in (f.full, f.slab, f.stairs)} == {
        n for n in source_ids if 'shingl' in n or 'thatch' in n}

    hr = recipes(hearth)
    ht_tags = {key: members(hearth, key) for key in ('block', 'item')}
    chip_tags = members(chip, 'item')
    workbench_tags = defaultdict(list)
    for p in sorted(chip.namelist()):
        if p.startswith('data/chipped/recipe/') and p.endswith('.json'):
            data = json.loads(chip.read(p))
            if data['type'] == 'chipped:workbench':
                for ingredient in data['ingredients']:
                    if 'tag' in ingredient:
                        workbench_tags['#' + ingredient['tag']].append(p)
    probe_path = snapshot / 'probe.log'
    probe = probe_path.read_text(errors='replace').splitlines() if probe_path.exists() else []
    live_planks = {line.split()[2]: line.split()[5].split(',') if len(line.split()) > 5 else []
                   for line in probe if line.startswith('COMPAT-RESULT carpenters_table ') and '_planks count=' in line}
    block_index = {}
    for family in family_index.values():
        for kind in ('full', 'slab', 'stairs'):
            name = getattr(family, kind)
            key = f'{HT}:{name}'
            block_index[key] = {'family': family.full, 'shape': kind, **models(hearth, key),
                                'item_model': models(hearth, key, item=True),
                                'tags': {k: v.get(key, []) for k, v in ht_tags.items()},
                                'recipes': hr.get(key, {}),
                                'direct_chipped_item_tags': chip_tags.get(key, [])}
            entries = block_index[key]['blockstate']['variants']
            if kind == 'stairs':
                assert len(entries) == 40
            elif kind == 'slab':
                assert set(entries) == {'type=top', 'type=bottom', 'type=double'}
            else:
                assert set(entries) == {''}
    assert not any(b['direct_chipped_item_tags'] for b in block_index.values())

    @lru_cache(maxsize=None)
    def reference(name: str) -> dict:
        key = f'chipped:{name}'
        ref = models(chip, key)
        tags = chip_tags.get(key, [])
        ref.update({'item_model': models(chip, key, item=True), 'workbench_item_tags': tags,
                    'workbench_recipe_paths_by_tag': {t: workbench_tags.get(t, []) for t in tags}})
        return ref

    @lru_cache(maxsize=None)
    def pic(ns: str, p: str) -> Image.Image:
        return image(chip if ns == 'chipped' else hearth, p)

    existing_pixels: dict[str, list[str]] = defaultdict(list)
    for z, ns in ((hearth, HT), (chip, 'chipped')):
        for path in sorted(z.namelist()):
            if path.startswith(f'assets/{ns}/textures/block/') and path.endswith('.png') and '/ctm/' not in path:
                with Image.open(BytesIO(z.read(path))) as im:
                    if im.size == (16, 16):
                        existing_pixels[sha256(im.convert('RGBA').tobytes()).hexdigest()].append(path)
    census = {}
    resolved_references = {}
    audited_jar_count = 0
    occupied_paths = set()
    for entry in lock['files']:
        jar_path = snapshot / entry['path']
        if jar_path.suffix == '.jar' and jar_path.is_file():
            audited_jar_count += 1
            with ZipFile(jar_path) as z:
                occupied_paths.update(p for p in z.namelist() if p.startswith(f'assets/{OUT}/'))
    for directory in (REPO / 'pack/chipped-brick-wool/resources', REPO / 'pack/overrides'):
        occupied_paths.update(p.relative_to(directory).as_posix() for p in directory.rglob('*')
                              if p.is_file() and f'assets/{OUT}/' in p.relative_to(directory).as_posix())
    assert not occupied_paths, occupied_paths

    archive = BytesIO()
    files: dict[str, bytes] = {}
    candidates = []
    previous = {}
    all_ids = set()
    all_fingerprints: dict[str, str] = {}
    previews = []
    blocked_preview = []
    duplicate_single_roles = []
    hay = {n.split(':')[1].removesuffix('_hay_block'): (n.split(':')[1], 'Wheat-fiber side and cut-end patterns; use the reference axis=y only.')
           for n, tags in chip_tags.items() if n.startswith('chipped:') and '#chipped:hay_block' in tags}
    assert len(hay) == 8

    for family in sorted(family_index.values(), key=lambda f: (bool(f.alias), f.full)):
        full_key = f'{HT}:{family.full}'
        base_model = shape_models(block_index[full_key])
        assert len(base_model) == 1
        base_roles = {k: texture_path(v) for k, v in base_model[0]['textures'].items()}
        shape_roles = ({'end': 'end', 'side': 'side', 'bottom': 'end', 'top': 'end'} if family.material == 'thatch'
                       else dict.fromkeys(('all', 'top', 'bottom', 'side'), 'all'))
        for n in (family.full, family.slab, family.stairs):
            for model in shape_models(block_index[f'{HT}:{n}']):
                for slot, ref_id in model['textures'].items():
                    assert texture_path(ref_id) == base_roles[shape_roles[slot]], (n, slot, ref_id)
        base_recipe = next(iter(hr.get(full_key, {}).values()), {})
        origin = ([entry['item'] for entry in base_recipe.get('key', {}).get('P', [])] or [None])[0]
        source_material = origin or {'terracotta': 'minecraft:terracotta', 'thatch': 'minecraft:wheat'}.get(family.material)
        native_blocks = {}
        comparisons = {'wood': WOOD, 'terracotta': CERAMIC, 'patchwork': PATCH, 'thatch': hay}[family.material]
        if origin:
            planks = origin.split(':')[1]
            for slug, (canonical, _) in comparisons.items():
                n = canonical.replace('oak_planks', planks)
                if asset('blockstates', f'chipped:{n}') in chip.namelist() and origin.startswith('minecraft:'):
                    native_blocks[slug] = f'chipped:{n}'
        comp_mod = [x['mod'] for x in base_recipe.get('fabric:load_conditions', []) if 'mod' in x]
        census[family.full] = {'material': family.material, 'source_material_id': source_material,
                               'source_ids': {kind: f'{HT}:{getattr(family, kind)}' for kind in ('full', 'slab', 'stairs')},
                               'palette_roles': base_roles, 'model_slot_to_palette_role': shape_roles,
                               'shares_palette_and_models_with': family.alias,
                               'fabric_recipe_conditions': base_recipe.get('fabric:load_conditions', []),
                               'source_availability': ('static registry entry; crafting recipe requires absent vanillabackport' if family.full == 'pale_oak_shingles'
                                                       else ('static conditional registration; matching compatibility mod is present in probe mod list' if comp_mod else 'static direct registry entry')),
                               'existing_coverage': {'exact_roof_shapes': 'Hearth & Timber packaged blockstate/model/loot assets; no substitute color-only variants generated',
                                                     'chipped_native_equivalents_for_raw_planks': native_blocks,
                                                     'wood_good_raw_planks_workbench_probe': (None if origin not in live_planks else live_planks[origin]),
                                                     'exact_roof_pattern_workbench_runtime': 'unverified; existing probe tests raw inputs, not roof IDs'}}
        if comp_mod and probe:
            assert any(f'- {comp_mod[0]} ' in x for x in probe), comp_mod
        for motif, (canonical, rationale) in comparisons.items():
            name = native_blocks.get(motif, f'chipped:{canonical}').split(':')[1]
            ref = reference(name)
            ref_state = ref['blockstate']
            candidate = {'source_block_ids': census[family.full]['source_ids'], 'chipped_template_block_id': f'chipped:{name}',
                         'candidate_output_ids': variants(family, motif), 'motif': motif, 'family': family.full,
                         'reason': rationale, 'texture_bindings': {}, 'textures': []}
            assert 'athena:loader' not in ref_state
            resolved_references[f'chipped:{name}'] = ref
            if family.alias:
                original = previous[(family.alias, motif)]
                if original['candidate_output_ids'] is None:
                    candidate['status'] = original['status']
                    candidate['candidate_output_ids'] = None
                    candidate['duplicate_of'] = {kind: value.replace(f'_{family.alias}', f'_{family.full}', 1)
                                                 for kind, value in original['duplicate_of'].items()}
                    candidate['reason'] += ' The unwaxed role set was already deduplicated, so the matching waxed candidate is omitted too.'
                else:
                    candidate['status'] = 'shares_unwaxed_textures'
                    candidate['texture_bindings'] = original['texture_bindings']
                    candidate['reason'] += ' Waxed state has its own ID but aliases the unwaxed stage models and PNGs.'
            else:
                ref_variant = ref_state['variants']['axis=y' if family.material == 'thatch' else '']
                ref_model = ref['models'][asset('models', ref_variant['model'])]
                assert set(ref_model['textures']) == set(base_roles), (family, name)
                assert ref_model['parent'].split(':')[-1] == base_model[0]['parent'].split(':')[-1]
                pending = []
                for role, base_path in sorted(base_roles.items()):
                    ref_path = texture_path(ref_model['textures'][role])
                    src, base = pic('chipped', ref_path), pic(HT, base_path)
                    out, mapping = recolor(src, base)
                    pixel_hash = sha256(out.tobytes()).hexdigest()
                    output_id = candidate['candidate_output_ids']['full']
                    suffix = '' if role == 'all' else ('_top' if role == 'end' else '_side')
                    p = texture_path(f'{output_id.split(":")[0]}:block/{output_id.split(":")[1]}{suffix}')
                    with BytesIO() as b:
                        out.save(b, format='PNG')
                        png = b.getvalue()
                    record = Texture(role, ref_path, base_path, p, out.size,
                                     {color_hex(k): color_hex(v) for k, v in mapping.items()}, pixel_hash,
                                     sha256(png).hexdigest())
                    pending.append((record, png, base, src, out))
                signatures = tuple(t.pixel_sha256 for t, *_ in pending)
                duplicate = previous.get((family.full, signatures))
                if duplicate or all(s in existing_pixels for s in signatures):
                    candidate['status'] = 'duplicate_existing_or_generated_pattern'
                    candidate['candidate_output_ids'] = None
                    candidate['duplicate_of'] = duplicate or {s: existing_pixels[s] for s in signatures}
                    candidate['reason'] += ' Entire role set duplicates an existing texture set; no new files.'
                else:
                    candidate['status'] = 'generated'
                    previous[(family.full, signatures)] = candidate['candidate_output_ids']
                    for t, png, base, src, out in pending:
                        old_path = all_fingerprints.get(t.pixel_sha256)
                        if old_path is None and t.pixel_sha256 in existing_pixels:
                            old_path = existing_pixels[t.pixel_sha256][0]
                        if old_path:
                            if old_path in files:
                                with Image.open(BytesIO(files[old_path])) as reused:
                                    assert reused.tobytes() == out.tobytes()
                            else:
                                assert pic(old_path.split('/')[1], old_path).tobytes() == out.tobytes()
                            candidate['texture_bindings'][t.role] = old_path
                            duplicate_single_roles.append({'family': family.full, 'motif': motif,
                                                           'binding': old_path, **asdict(t)})
                        else:
                            assert t.packaged_path not in files
                            files[t.packaged_path] = png
                            all_fingerprints[t.pixel_sha256] = t.packaged_path
                            candidate['textures'].append(asdict(t))
                            candidate['texture_bindings'][t.role] = t.packaged_path
                        if len(previews) < 18 and (family.full, motif) in {
                            ('oak_shingles', 'shavings'), ('aspen_shingles', 'brick_bond'),
                            ('swamp_cypress_shingles', 'tiled'), ('terracotta_shingles', 'scales'),
                            ('terracotta_shingles', 'cut_ceramic'), ('patchwork_shingles', 'checkered'),
                            ('thatch', 'detailed'), ('aged_thatch', 'bundled'),
                        }:
                            previews.append((f'{family.full} / {name} / {t.role}', base, src, out))
            previous[(family.full, motif)] = candidate
            if candidate['candidate_output_ids']:
                ids = set(candidate['candidate_output_ids'].values())
                assert not ids & all_ids
                all_ids.update(ids)
                assert set(candidate['texture_bindings']) == set(base_roles)
            candidates.append(candidate)

    for motif, (name, family_name) in CTM.items():
        ref = reference(name)
        state = ref['blockstate']
        assert state['athena:loader'] == 'athena:ctm'
        assert set(state['ctm_textures']) == {'empty', 'center', 'horizontal', 'vertical', 'particle'}
        for v in state['ctm_textures'].values():
            assert texture_path(v) in chip.namelist()
        resolved_references[f'chipped:{name}'] = ref
        family = family_index[family_name]
        blocked_ids = variants(family, motif)
        assert not set(blocked_ids.values()) & all_ids
        candidates.append({'source_block_ids': census[family_name]['source_ids'], 'chipped_template_block_id': f'chipped:{name}',
                           'candidate_output_ids': blocked_ids, 'family': family_name, 'motif': motif,
                           'status': 'blocked_incompatible_connected_roles', 'textures': [],
                           'reference_ctm_role_paths': {role: texture_path(v) for role, v in state['ctm_textures'].items()},
                           'reason': 'Athena full-cube connection and particle slots have no counterpart in Hearth & Timber roof blockstates or shaped UV models. A particle-only recolor would omit active pattern roles; no geometry/loader changes allowed.'})
        if motif == 'overlapping_tiles':
            blocked_preview.append(('terracotta_shingles / overlapping_stone_tiles / Athena CTM',
                                    pic(HT, census[family_name]['palette_roles']['all']),
                                    pic('chipped', texture_path(state['ctm_textures']['particle'])), None))

    rejected = {}
    for name, reason in REJECTED.items():
        key = f'chipped:{name}'
        rejected[key] = {'status': 'incompatible_or_outside_roof_pattern', 'reason': reason, **reference(name)}
    native_shapes = [p for p in chip.namelist() if p.startswith('assets/chipped/blockstates/') and any(
        k in p for k in ('shingle', 'roof', 'thatch', '_stairs', '_slab'))]
    missing = [{'family_group': name, 'status': 'missing_native_reference', 'chipped_template_block_id': None,
                'reason': reason} for name, reason in (
        ('all roofing shapes', 'Chipped has no roof/shingle/thatch state or matching stair/slab set. Its tiny-layered *_slabs IDs are cube_all full-block imitations, not actual slab models.'),
        ('patchwork', 'No Chipped mixed wood-and-terracotta roof or per-material texture roles; only two-color visual analogues qualify.'),
        ('thatch', 'No Chipped non-axial weathering/waxed roof chain; hay is a two-role donor only, never a blockstate or behavior donor.'),
    )]
    with ZipFile(archive, 'w') as z:
        for p, png in sorted(files.items()):
            z.writestr(p, png)
    with ZipFile(archive) as z:
        assert set(z.namelist()) == set(files)
        for c in candidates:
            for t in c['textures']:
                p = t['packaged_path']
                assert p.startswith(f'assets/{OUT}/textures/block/') and p.endswith('.png')
                src, target = pic('chipped', t['reference']), pic(HT, t['target_palette'])
                out = image(z, p)
                palette = {x[:3] for x in target.get_flattened_data() if x[3]}
                assert out.size == src.size == tuple(t['size'])
                assert out.getchannel('A').tobytes() == src.getchannel('A').tobytes()
                by_color = defaultdict(set)
                for a, b in zip(src.get_flattened_data(), out.get_flattened_data(), strict=True):
                    if a[3]:
                        assert b[:3] in palette
                        assert color_hex(b[:3]) == t['rgb_map'][color_hex(a[:3])]
                        by_color[a[:3]].add(b[:3])
                    else:
                        assert a == b
                assert all(len(v) == 1 for v in by_color.values())
                assert sha256(z.read(p)).hexdigest() == t['png_sha256']
                assert sha256(out.tobytes()).hexdigest() == t['pixel_sha256']
    wood_classes = [p for p in wood_good.namelist() if p.startswith('net/mehvahdjukaar/every_compat/modules/chipped/') and p.endswith('.class')]
    stone_classes = [p for p in stone_zone.namelist() if p.startswith('net/mehvahdjukaar/stone_zone/modules/chipped/') and p.endswith('.class')]
    assert not any('hearth_and_timber' in p or 'shingles' in p for z in (wood_good, stone_zone) for p in z.namelist())
    bucket = Counter((c['status'], family_index[c['family']].material) for c in candidates)
    manifest = {
        'schema': 1, 'namespace': OUT, 'target': {'pack': lock['version'], 'minecraft': lock['minecraft'], 'loader': 'Fabric'},
        'inputs': {k: {field: v[field] for field in ('path', 'version', 'hashes')} for k, v in selected.items()},
        'totals': {'families': len(family_index), 'source_blocks': len(block_index), 'packaged_pngs': len(files),
                   'candidate_block_ids_with_complete_texture_bindings': len(all_ids), 'connected_blocks_blocked': 3 * len(CTM),
                   'per_material_and_status_family_pattern_pairs': {f'{status}:{m}': n for (status, m), n in sorted(bucket.items())}},
        'scope': 'Static texture research only. No new registration, workbench recipes, data pack, or deployed assets. No reorientation or cloning of existing color-only shingles.',
        'application_contract': {'geometry': 'Apply the complete textures to the source model paths and slots in source_blocks. Copy source model parents and blockstate entries, including rotations, weights, UV lock and references, changing only candidate IDs/model references and texture paths. Do not copy the Chipped blockstate.',
                                 'role_resolution': 'For one-role shingles use all for cube_all and for the slab/stair bottom, top and side. For thatch use end for cube_column end and slab/stair top & bottom; use side for all side slots. Double slab uses the candidate full model. Item keeps the source item model role. Waxed variants use the same artwork and model role set as their unwaxed counterparts.',
                                 'recipe_policy': 'Source recipes, recipe group when defined, and tag membership are evidence, not installed changes. A new roof workbench group (if implemented) must be per exact full/slab/stairs input, reversible, with no vanilla plank/hay/stone tag pollution. Keep thatch weathering/wax transitions separate from the workbench.',
                                 'palette_rule': 'Luma-ranked RGB, stable lexicographic tiebreak, evenly spaced nearest target rank (ties up); alpha and every coordinate unchanged, hidden RGB on alpha=0 retained. Shorter target palettes merge shade classes, never spatial pixels; exact RGB maps recorded.'},
        'existing_coverage_evidence': {
            'exact_roof_runtime': 'Not tested. The read-only probe only tests selected non-roof workbench inputs.',
            'wood_good_chipped_module_classes': sorted(wood_classes), 'stone_zone_chipped_module_classes': sorted(stone_classes),
            'chipped_shape_name_hits': native_shapes, 'static_jar_id_collision_scan_count': audited_jar_count,
            'static_asset_namespace_collisions': sorted(occupied_paths),
            'note': 'Locked Chipped item tags contain no H&T roof IDs. Wood Good ChippedMainModule uses WoodType planks; Stone Zone ChippedModule uses StoneType geology (javap evidence in README). Macaw roofing modules are unrelated. No claim that no dynamic entries can exist.',
        },
        'families': census, 'source_blocks': block_index, 'references': dict(sorted(resolved_references.items())),
        'candidates': candidates, 'missing_references': missing, 'other_reference_rejections': rejected,
        'duplicate_role_reuse': duplicate_single_roles,
    }
    target_root = ROOT / 'assets'
    current = {p.relative_to(ROOT).as_posix() for p in target_root.rglob('*.png')}
    sheet = preview(previews + blocked_preview)
    if args.verify:
        with Image.open(ROOT / 'comparison.png') as saved_sheet:
            assert saved_sheet.size == sheet.size and saved_sheet.tobytes() == sheet.tobytes()
        assert current == set(files), (current - set(files), set(files) - current)
        for p, data in files.items():
            assert (ROOT / p).read_bytes() == data, p
        recorded = json.loads((ROOT / 'manifest.json').read_text())
        assert recorded == json.loads(json.dumps(manifest)), 'manifest differs'
    else:
        for stale in sorted(current - set(files)):
            (ROOT / stale).unlink()
        for p, data in sorted(files.items()):
            target = ROOT / p
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        json_dump(ROOT / 'manifest.json', manifest)
        sheet.save(ROOT / 'comparison.png')
    print(json.dumps(manifest['totals'], indent=2))


if __name__ == '__main__':
    main()
