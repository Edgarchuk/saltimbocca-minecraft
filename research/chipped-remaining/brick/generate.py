#!/usr/bin/env python3
"""Build and statically verify the six Lili's Pottery Chipped brick families."""

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256, sha512
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PACKAGE = HERE / 'resources'
NS = 'saltimbocca_chipped_materials'
POTTERY = 'lilis_pottery'
FAMILIES = ('handmade', 'black', 'blue', 'red', 'white', 'yellow')
GROUPS = ('bricks', 'borderless_bricks')
LEGACY = 'offset_blue_bricks'
BASE_PACK = ROOT / 'pack/chipped-brick-wool/resources'
APPROVED_JAR = ROOT / 'pack/packwiz/mods/saltimbocca-chipped-brick-wool.jar'
APPROVED_HASHES = {
    LEGACY: '6c848e0f568e1c5b216ded73cfad800287f42223e3d1f892a3dabd6384eda9a3',
    'knitted_tweed_wool': '02006e05be47195e49a0f7e8a44c87b945b41ec54d25effd9d4936a202613f34',
}
SLUGS = ('chipped', 'lets-do-lilis-pottery', 'every-compat', 'stone-zone', 'athena-ctm')
# Chipped's authored grout RGBs (the remaining 13 are the fired-clay/shadow ramp).
SOURCE_GROUT = '8b6e67 a2867d a9948d'
# Explicit grout anchors/colors sampled from each Pottery material. Face colors are
# the complement, including the terracotta/clay hues on all three handmade faces.
GROUT = {
    'handmade': '564b4a 5e5553 6a5d59 736862 796f6a 887b6f 9e9185 a7998f b0a399 b3a79f b7aaa0 b9aca2 b9ada3 baaea6 bdb0a9 bdb9b1',
    'black': '6b5d4b 6f614f 7a6d5b',
    'blue': 'a4a6af b5b5b5 c1c1c1',
    'red': '4d4443 564e4d 5e5655',
    'white': '8b8367 9b947d',
    'yellow': '8b8367 9b947d b3ae9e',
}

RGB = tuple[int, int, int]
Json = dict  # Raw Minecraft JSON (retained for exact structural substitution).


@dataclass(frozen=True)
class Template:
    group: str
    stem: str
    state: Json
    block_model: Json
    item_model: Json

    @property
    def roles(self) -> dict[str, str]:
        return ({f'model.{k}': v for k, v in self.block_model['textures'].items()}
                | {f'athena.{k}': v for k, v in self.state.get('ctm_textures', {}).items()})

    @property
    def flags(self) -> list[str]:
        return ([self.state['athena:loader']] if 'athena:loader' in self.state else []) + [
            word for word in ('pillar', 'column', 'slabs') if word in self.stem.split('_')]


@dataclass(frozen=True)
class Base:
    family: str
    models: tuple[str, ...]
    textures: tuple[str, ...]
    swatches: frozenset[RGB]

    @property
    def stem(self) -> str:
        return f'{self.family}_bricks'


def asset(kind: str, identifier: str, extension: str = 'json') -> str:
    ns, stem = identifier.split(':', 1)
    return f'assets/{ns}/{kind}/{stem}.{extension}'


def texture(identifier: str) -> str:
    return asset('textures', identifier, 'png')


def model(identifier: str) -> str:
    return asset('models', identifier)


def read_json(jar: ZipFile, path: str) -> Json:
    return json.loads(jar.read(path))


def rgba(data: bytes) -> Image.Image:
    with Image.open(BytesIO(data)) as image:
        return image.convert('RGBA')


def pixels(im: Image.Image) -> tuple:
    return im.get_flattened_data()


def swatches(im: Image.Image) -> set[RGB]:
    return {p[:3] for p in pixels(im)}


def hexes(text: str) -> set[RGB]:
    return {tuple(bytes.fromhex(value)) for value in text.split()}


def rgbhex(color: RGB) -> str:
    return bytes(color).hex()


def shade(rgb: RGB) -> tuple[int, RGB]:
    return (sum(c * w for c, w in zip(rgb, (2126, 7152, 722))), rgb)


def match_ramp(old: set[RGB], new: set[RGB]) -> dict[RGB, RGB]:
    # Rank within clay/grout separately. Sample exact target anchors at integer
    # indices; interpolate only when the target doesn't have as many swatches.
    source, target = sorted(old, key=shade), sorted(new, key=shade)
    denominator = len(source) - 1
    result = {}
    for i, color in enumerate(source):
        q, r = divmod(i * (len(target) - 1), denominator)
        near = target[q]
        if r and len(target) >= len(source):
            near = target[q + (2 * r >= denominator)]
        elif r:
            near = tuple((a * (denominator - r) + b * r + denominator // 2) // denominator
                         for a, b in zip(near, target[q + 1]))
        result[color] = near
    return result


def read_templates(chipped: ZipFile) -> tuple[Template, ...]:
    out = []
    recipe = read_json(chipped, 'data/chipped/recipe/mason_table.json')
    assert recipe['type'] == 'chipped:workbench'
    for group in GROUPS:
        assert {'tag': f'chipped:{group}'} in recipe['ingredients']
        items = read_json(chipped, f'data/chipped/tags/item/{group}.json')['values']
        assert items == read_json(chipped, f'data/chipped/tags/block/{group}.json')['values']
        assert items[0] == 'bricks' and len(items) == 66 and len(set(items)) == 66
        for bid in sorted(items[1:]):
            ns, stem = bid.split(':')
            assert ns == 'chipped'
            state = read_json(chipped, asset('blockstates', bid))
            block = read_json(chipped, model(f'chipped:block/{stem}'))
            item = read_json(chipped, model(f'chipped:item/{stem}'))
            assert state['variants'] == {'': {'model': f'chipped:block/{stem}'}}
            assert item == {'parent': f'chipped:block/{stem}'}
            loader = state.get('athena:loader')
            expected = {
                None: set(), 'athena:ctm': {'center', 'empty', 'horizontal', 'particle', 'vertical'},
                'athena:pillar': {'bottom', 'center', 'particle', 'self', 'top'},
                'athena:giant': {'1', '2', '3', '4', 'particle'},
            }[loader]
            assert set(state.get('ctm_textures', {})) == expected
            assert set(block['textures']) == ({'side', 'particle', 'end'} if loader == 'athena:pillar' else {'all'})
            assert block['parent'] == ('minecraft:block/cube_column' if loader == 'athena:pillar' else 'minecraft:block/cube_all')
            assert set(block) == {'parent', 'textures'}
            out.append(Template(group, stem, state, block, item))
    return tuple(out)


def read_bases(pottery: ZipFile) -> tuple[Base, ...]:
    out = []
    for family in FAMILIES:
        stem = f'{family}_bricks'
        states = read_json(pottery, asset('blockstates', f'{POTTERY}:{stem}'))['variants']['']
        if not isinstance(states, list):
            states = [states]
        models = tuple(model(entry['model']) for entry in states)
        textures = tuple(texture(read_json(pottery, path)['textures']['all']) for path in models)
        out.append(Base(family, models, textures, frozenset().union(*(
            swatches(rgba(pottery.read(f))) for f in textures))))
    return tuple(out)


def candidate(template: Template, base: Base) -> str:
    key = template.stem.replace(template.group, 'MATERIAL', 1)
    if key == 'MATERIAL_bricks':
        return f'laid_{base.stem}' if template.group == 'bricks' else f'borderless_{base.stem}'
    # No repeated "_bricks_bricks" for names that already end in bricks.
    key = key.replace('MATERIAL_bricks', 'MATERIAL').replace('MATERIAL', base.stem)
    if template.group == 'borderless_bricks':
        key = 'borderless_' + key
    return key


def replace_values(node, substitutions: dict[str, str]):
    if isinstance(node, dict):
        return {key: replace_values(value, substitutions) for key, value in node.items()}
    if isinstance(node, list):
        return [replace_values(value, substitutions) for value in node]
    return substitutions.get(node, node) if isinstance(node, str) else node


def write_json(path: Path, data, indent: int | None = None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=indent, ensure_ascii=False) + '\n', encoding='utf-8')


def package_image(path: Path, image: Image.Image):
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)


def digest(image: Image.Image) -> str:
    return sha256(f'{image.width}x{image.height}\0'.encode() + image.tobytes()).hexdigest()


def compare(chipped_png, pottery: ZipFile, bases: tuple[Base, ...], output_png):
    samples = [
        ('Offset', 'bricks/offset_bricks_bricks'),
        ('Cracked disordered', 'bricks/cracked_disordered_bricks_bricks'),
        ('Borderless rounded', 'borderless_bricks/rounded_borderless_bricks_bricks'),
        ('Edged CTM center', 'bricks/ctm/edged_bricks_bricks_ctm/3'),
        ('Massive fallback', 'bricks/massive_bricks_bricks'),
        ('Curly pillar side', 'bricks/curly_bricks_pillar'),
        ('Curly pillar top', 'bricks/ctm/curly_bricks_pillar/1'),
        ('Curly pillar end', 'bricks/polished_bricks'),
    ]
    im = Image.new('RGB', (955, 960), '#181d24')
    draw = ImageDraw.Draw(im)
    title, body, small = (ImageFont.load_default(size=s) for s in (27, 16, 13))
    draw.text((20, 15), "Lili's Pottery + Chipped 4.0.2 | Brick patterns", fill='#ffffff', font=title)
    draw.text((20, 52), 'Original Chipped pixels, recolored in place  |  * Approved blue offset shown unchanged', fill='#bac8d9', font=body)
    cols = ('Chipped ref.', *(base.family.title() for base in bases))
    for col, label in enumerate(cols):
        draw.text((198 + col * 107, 86), label, fill='#ffffff', font=body)
    for row in range(len(samples) + 1):
        y = 110 + row * 93
        if row % 2 == 0:
            draw.rectangle((10, y, 944, y + 88), fill='#242d37')
        draw.text((20, y + 16), 'Pottery base' if not row else samples[row - 1][0], fill='#ffffff', font=body)
        if not row:
            draw.text((20, y + 39), 'First handmade face shown', fill='#bac8d9', font=small)
        for col, base in enumerate((None,) + bases):
            x = 200 + col * 107
            if row == 0:
                sample = rgba(pottery.read(base.textures[0])) if base else None
            else:
                ref = 'chipped:block/' + samples[row - 1][1]
                sample = output_png(base.family, ref) if base else chipped_png(ref)
            if sample:
                im.paste(sample.resize((72, 72), Image.Resampling.NEAREST), (x, y + 7))
                if row == 1 and base and base.family == 'blue':
                    draw.text((x + 76, y + 8), '*', fill='#ffffff', font=body)
    im.save(HERE / 'comparison.png')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mods', type=Path, help='Directory with original lock-named JARs')
    parser.add_argument('--compat-log', type=Path, help='Optional archived Every Compat runtime probe')
    args = parser.parse_args()
    snapshot_link = Path('/tmp/salt-everycompat-test-dir')
    snapshot = Path(snapshot_link.read_text().strip()) / 'run' if snapshot_link.is_file() else None
    mods = args.mods or (snapshot / 'mods' if snapshot else None)
    if mods is None:
        parser.error('specify --mods')
    compat_log = args.compat_log or (snapshot / 'probe.log' if snapshot and mods == snapshot / 'mods' else None)
    with ExitStack() as stack:
        build(mods, compat_log, stack)


def build(mods: Path, compat_log: Path | None, stack: ExitStack):
    lock = json.loads((ROOT / 'pack/lock.json').read_text(encoding='utf-8'))
    jars = {}
    pins = {}
    locked_ids = set()
    locked_count = 0
    for entry in lock['files']:
        name = Path(entry['path']).name
        jar_path = mods / name
        if jar_path.suffix != '.jar' or not jar_path.is_file():
            continue
        actual = sha512(jar_path.read_bytes()).hexdigest()
        assert actual == entry['hashes']['sha512'], entry['path']
        locked_count += 1
        with ZipFile(jar_path) as jar:
            locked_ids.update(path for path in jar.namelist() if path.startswith(f'assets/{NS}/blockstates/'))
        if entry['slug'] in SLUGS:
            jars[entry['slug']] = stack.enter_context(ZipFile(jar_path))
            pins[entry['slug']] = {k: entry[k] for k in ('path', 'version', 'hashes')}
    assert set(jars) == set(SLUGS), f'Missing lock JARs: {set(SLUGS) - set(jars)}'
    chipped, pottery, wood, stone, _athena = (jars[slug] for slug in SLUGS)
    templates, bases = read_templates(chipped), read_bases(pottery)
    source_ids = {f'{POTTERY}:{b.stem}' for b in bases}
    all_refs = sorted({ref for t in templates for ref in t.roles.values()})
    assert set(map(texture, all_refs)) == {p for p in chipped.namelist() if p.endswith('.png') and any(
        p.startswith(f'assets/chipped/textures/block/{g}/') for g in GROUPS)}
    assert not any(texture(ref) + '.mcmeta' in chipped.namelist() for ref in all_refs)

    @lru_cache(maxsize=None)
    def chipped_png(ref: str) -> Image.Image:
        return rgba(chipped.read(texture(ref)))

    all_colors = set().union(*(swatches(chipped_png(ref)) for ref in all_refs))
    source_grout = hexes(SOURCE_GROUT)
    assert len(all_colors) == 16 and source_grout <= all_colors
    asset_sets = {}
    preserved = {}
    existing_ids = locked_ids | {str(p.relative_to(BASE_PACK)) for p in BASE_PACK.glob(f'assets/{NS}/blockstates/*.json')}
    with ZipFile(APPROVED_JAR) as approved:
        existing_ids.update(p for p in approved.namelist() if p.startswith(f'assets/{NS}/blockstates/'))
        for stem, expected in APPROVED_HASHES.items():
            paths = [asset('blockstates', f'{NS}:{stem}'), model(f'{NS}:block/{stem}'),
                     model(f'{NS}:item/{stem}'), texture(f'{NS}:block/{stem}')]
            assert all((BASE_PACK / p).read_bytes() == approved.read(p) for p in paths), stem
            assert sha256(approved.read(paths[-1])).hexdigest() == expected
            preserved[f'{NS}:{stem}'] = {'paths': paths, 'png_sha256': expected}
    original_legacy = rgba((BASE_PACK / texture(f'{NS}:block/{LEGACY}')).read_bytes())
    compare_ref = chipped_png('chipped:block/bricks/offset_bricks_bricks')
    legacy_colors = defaultdict(set)
    for old, new in zip(pixels(compare_ref), pixels(original_legacy), strict=True):
        legacy_colors[old[:3]].add(new[:3])
    preserved[f'{NS}:{LEGACY}']['single_rgb_lut_against_current_template'] = all(
        len(swatches) == 1 for swatches in legacy_colors.values())
    preserved[f'{NS}:{LEGACY}']['size_and_alpha_match_current_template'] = (
        original_legacy.size == compare_ref.size and
        original_legacy.getchannel('A').tobytes() == compare_ref.getchannel('A').tobytes())

    # Static tag membership in the exact source/compat inputs plus a historical runtime control.
    source_tags = defaultdict(list)
    for slug, jar in jars.items():
        for path in jar.namelist():
            if re.fullmatch(r'data/[^/]+/tags/(?:block|item|blocks|items)/.+\.json', path):
                values = read_json(jar, path).get('values', [])
                for bid in source_ids & {v if isinstance(v, str) else v.get('id') for v in values}:
                    source_tags[bid].append(f'{slug}!/{path}')
    assert all(not any('/data/chipped/' in t for t in tags) for tags in source_tags.values())
    wood_module = 'net/mehvahdjukaar/every_compat/modules/chipped/'
    wood_classes = sorted(p for p in wood.namelist() if p.startswith(wood_module) and p.endswith('.class'))
    stone_module = 'net/mehvahdjukaar/stone_zone/modules/chipped/ChippedModule.class'
    stone_type = 'net/mehvahdjukaar/stone_zone/api/set/stone/StoneTypeRegistry.class'
    rock_type = 'net/mehvahdjukaar/stone_zone/api/set/RockType.class'
    assert wood_classes and stone_module in stone.namelist()
    assert b'andesite_bricks' in stone.read(stone_module)
    assert b'_bricks?' in stone.read(stone_type) and b'findFirstInRegistry' in stone.read(rock_type)
    assert all(not any(f'assets/{ns}/blockstates/ch/{POTTERY}/' in p for p in jar.namelist())
               for ns, jar in [('everycomp', wood), ('stonezone', stone)])
    log_text = compat_log.read_text(encoding='utf-8') if compat_log and compat_log.is_file() else ''
    historical = next((line.strip() for line in log_text.splitlines() if
                       line.startswith('COMPAT-RESULT mason_table lilis_pottery:blue_bricks count=0 ')), None)

    candidates, families, files = [], {}, set()
    png_index, source_pairs = defaultdict(list), {}
    appearance_index = defaultdict(list)
    result_by_ref = {}
    seen_ids = set()
    by_family_totals = {}
    for base in bases:
        grout = hexes(GROUT[base.family])
        pot_id = f'{POTTERY}:{base.stem}'
        assert grout < base.swatches
        lut = match_ramp(all_colors - source_grout, base.swatches - grout) | match_ramp(source_grout, grout)
        assert set(lut) == all_colors and len(set(lut.values())) == len(lut), base.family
        primary_ids = {t.state['variants']['']['model']: candidate(t, base) for t in templates}
        primary_refs = {f'chipped:block/{t.group}/{t.stem}': primary_ids[f'chipped:block/{t.stem}'] for t in templates}
        assert set(primary_refs) <= set(all_refs)
        ids_for_refs = {ref: (f'{NS}:block/{primary_refs[ref]}' if ref in primary_refs else
                             f'{NS}:block/brick_ctm/{base.family}/{ref.split("/", 1)[1]}') for ref in all_refs}
        assert len(set(ids_for_refs.values())) == len(all_refs)
        start_files = len(files)
        for ref, out_ref in ids_for_refs.items():
            original = chipped_png(ref)
            p = texture(out_ref)
            if out_ref == f'{NS}:block/{LEGACY}':
                result_by_ref[base.family, ref] = original_legacy
                continue  # never stage or regenerate the approved block
            transformed = Image.new('RGBA', original.size)
            transformed.putdata([lut[pixel[:3]] + (pixel[3],) for pixel in pixels(original)])
            assert p not in files and not (BASE_PACK / p).exists()
            files.add(p)
            package_image(PACKAGE / p, transformed)
            saved = rgba((PACKAGE / p).read_bytes())
            # Independently validate the serialized coordinates, alpha and inverse pattern.
            inverse = {v: k for k, v in lut.items()}
            assert saved.size == original.size and all(
                inverse[new[:3]] == old[:3] and new[3] == old[3]
                for old, new in zip(pixels(original), pixels(saved), strict=True)), p
            result_by_ref[base.family, ref] = saved
            source_pairs[p] = digest(original)
            png_index[digest(saved)].append(p)
        by_family_totals[base.family] = {'generated_pngs': len(files) - start_files}
        material_tag = f'{NS}:{base.stem}'
        source_recipe = f'data/{POTTERY}/recipe/{base.stem}.json'
        assert read_json(pottery, source_recipe)['result']['id'] == pot_id
        companions = (base.family, f'{base.family}_block', f'block_{base.family}')
        missing_companions = [name for name in companions
                              if asset('blockstates', f'{POTTERY}:{name}') not in pottery.namelist()]
        assert len(missing_companions) == len(companions)
        families[base.family] = {
            'source_mod': POTTERY, 'source_block_id': pot_id, 'source_blockstate': asset('blockstates', pot_id),
            'source_models': base.models, 'source_textures': base.textures, 'source_recipe': source_recipe,
            'source_tags_in_audited_jars': sorted(source_tags[pot_id]),
            'runtime_pre_addon_compat': {'status': 'observed_zero' if historical and base.family == 'blue' else 'unverified',
                                         'log_line': historical if base.family == 'blue' else None},
            'stonezone_static_missing_companion_blockstates': missing_companions,
            'target_palette_hex': sorted(map(rgbhex, base.swatches)),
            'grout_palette_hex': sorted(map(rgbhex, grout)),
            'rgb_lut_hex': {rgbhex(k): rgbhex(v) for k, v in sorted(lut.items())},
            'proposed_material_item_tag': material_tag,
            'proposed_recipe': {'id': material_tag, 'type': 'chipped:workbench', 'workbench': 'chipped:mason_table',
                                'ingredients': [{'tag': material_tag}]},
        }
        for t in templates:
            name = candidate(t, base)
            bid = f'{NS}:{name}'
            assert bid not in seen_ids, bid
            seen_ids.add(bid)
            legacy = name == LEGACY
            state_path = asset('blockstates', bid)
            path_block = model(f'{NS}:block/{name}')
            path_item = model(f'{NS}:item/{name}')
            files_out = {'blockstate': state_path, 'block_model': path_block, 'item_model': path_item}
            assert (state_path in existing_ids) == legacy, state_path
            candidate_roles = {role: ids_for_refs[ref] for role, ref in t.roles.items()}
            for ref in candidate_roles.values():
                target = BASE_PACK if ref == f'{NS}:block/{LEGACY}' else PACKAGE
                assert (target / texture(ref)).is_file()
            if not legacy:
                substitutions = ids_for_refs | {f'chipped:block/{t.stem}': f'{NS}:block/{name}'}
                for path, data in zip(files_out.values(), (t.state, t.block_model, t.item_model), strict=True):
                    assert path not in files and not (BASE_PACK / path).exists(), path
                    files.add(path)
                    replacement = replace_values(data, substitutions)
                    write_json(PACKAGE / path, replacement)
                    assert json.loads((PACKAGE / path).read_text(encoding='utf-8')) == replacement
                assert json.loads((PACKAGE / path_block).read_text(encoding='utf-8'))['textures'] == {
                    role.split('.', 1)[1]: value for role, value in candidate_roles.items() if role.startswith('model.')}
                remapped_state = json.loads((PACKAGE / state_path).read_text(encoding='utf-8'))
                assert remapped_state.get('ctm_textures', {}) == {
                    role.split('.', 1)[1]: value for role, value in candidate_roles.items() if role.startswith('athena.')}
            info = {'source_mod': POTTERY, 'source_block_id': pot_id,
                    'chipped_template_block_id': f'chipped:{t.stem}', 'candidate_output_id': bid,
                    'status': 'preserved_existing' if legacy else 'generated',
                    'reason': ('Approved existing block and assets; excluded from the generated resource tree.' if legacy else
                               'Every original texture role is present and recolored with the same per-family RGB map.'),
                    'packaged_paths': files_out, 'package_root': 'pack/chipped-brick-wool/resources' if legacy else 'resources',
                    'template_tags': {'item': f'chipped:{t.group}', 'block': f'chipped:{t.group}'},
                    'candidate_item_tag_and_recipe_group': material_tag,
                    'candidate_tool_tag': 'minecraft:mineable/pickaxe', 'flags': t.flags,
                    'template_block_parent': t.block_model['parent'], 'template_item_model_parent': t.item_model['parent'],
                    'template_blockstate_options': {k: v for k, v in t.state.items() if k != 'ctm_textures'},
                    'textures': {role: {'template': texture(ref), 'candidate': texture(candidate_roles[role])}
                                 for role, ref in t.roles.items()}}
            candidates.append(info)
            visual_settings = (t.block_model['parent'], t.state.get('athena:loader'),
                               t.state.get('width'), t.state.get('height'))
            target_signatures = tuple(sorted((role, digest(result_by_ref[base.family, ref]))
                                             for role, ref in t.roles.items()))
            template_signatures = tuple(sorted((role, digest(chipped_png(ref))) for role, ref in t.roles.items()))
            appearance_index[visual_settings, target_signatures].append((bid, template_signatures))
        asset_sets[base.family] = {f'{NS}:{candidate(t, base)}' for t in templates}
    assert files == {str(path.relative_to(PACKAGE)) for path in PACKAGE.rglob('*') if path.is_file()}, 'unexpected/stale resource files'
    duplicate_groups = []
    for paths in png_index.values():
        if len(paths) > 1:
            inherited = len({source_pairs[p] for p in paths}) == 1
            assert inherited, f'New pixel-identical outputs: {paths}'
            duplicate_groups.append(sorted(paths))
    identical_appearance_groups = []
    for group in appearance_index.values():
        if len(group) > 1:
            assert len({source for _, source in group}) == 1, group
            identical_appearance_groups.append(sorted(bid for bid, _ in group))
    for base in bases:
        for t in templates:
            primary = result_by_ref[base.family, f'chipped:block/{t.group}/{t.stem}']
            assert all(digest(primary) != digest(rgba(pottery.read(path))) for path in base.textures), (base.family, t.stem)
    for family, ids in asset_sets.items():
        families[family]['proposed_recipe_tag_values'] = sorted(ids | {families[family]['source_block_id']})
    compare(chipped_png, pottery, bases, lambda family, ref: result_by_ref[family, ref])
    synthesis = {
        'families': len(bases), 'chipped_templates': len(templates), 'candidate_blocks': len(candidates),
        'statuses': dict(Counter(row['status'] for row in candidates)),
        'template_flag_counts': dict(Counter(flag for template in templates for flag in template.flags)),
        'texture_references_per_family': len(all_refs), 'pngs_generated': len(source_pairs),
        'json_models_and_blockstates_generated': len(files) - len(source_pairs),
        'pixel_identical_groups_inherited_from_source': len(duplicate_groups),
        'pixel_identical_groups_introduced': 0,
        'render_equivalent_groups_inherited_from_source': len(identical_appearance_groups),
        'blocked_assets': 0, 'by_family': by_family_totals,
    }
    doc = {
        'summary': synthesis, 'lock': 'pack/lock.json', 'locked_installed_jars_checked': locked_count,
        'input_jars': pins, 'preserved_approved_blocks': preserved,
        'scope': {'base': 'minecraft:bricks', 'template_tags': [f'chipped:{g}' for g in GROUPS],
                  'intersection_rule': 'All Chipped Mason item/block tag members whose group has the same vanilla base as the approved Chipped template (including the alternate borderless group); exclude the vanilla base itself.',
                  'excluded_separate_vanilla_material_groups': ['chipped:mud_bricks', 'chipped:nether_bricks',
                    'chipped:red_nether_bricks', 'chipped:mossy_stone_bricks'],
                  'out_of_scope': 'Other stone palette groups, Pottery slabs/stairs/walls/chiseled blocks, and gameplay registration.'},
        'coverage_evidence': {'static_already_covered': False, 'wood_good_chipped_classes': wood_classes,
            'stonezone_chipped_class': stone_module, 'stonezone_type_detection_classes': [stone_type, rock_type],
            'stonezone_type_detection': 'Default *_bricks branch requires a companion block for the captured type; bare type, type_block and block_type blockstates are absent. No packaged Pottery compat IDs or Chipped tag membership found in audited input JARs. Static heuristics are not registry proof.',
            'historical_probe_log_sha256': sha256(log_text.encode()).hexdigest() if historical else None,
            'generated_runtime': 'not tested; no registration, gameplay recipes/tags or deployment in this deliverable'},
        'verification': {'coordinate_and_alpha': 'For each saved PNG, undo its family-wide injective RGB LUT at each original pixel index and assert byte-exact RGBA plus dimensions.',
                         'existing_id_check': 'No additions collide with shipped custom JAR or active source blockstates; lock JARs present in supplied mods directory scan for namespace collisions. Retained ID is the only expected match.',
                         'inherited_identical_texture_paths': duplicate_groups,
                         'inherited_render_equivalent_block_ids': identical_appearance_groups},
        'families': families, 'candidates': candidates,
    }
    write_json(HERE / 'manifest.json', doc, indent=2)
    print(json.dumps(synthesis, indent=2))


if __name__ == '__main__':
    main()
