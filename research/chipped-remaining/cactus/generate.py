#!/usr/bin/env python3
"""Build and verify the asset-only cactus experiment from SHA-512 locked JARs."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from hashlib import sha256, sha512
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
NS = 'saltimbocca_chipped_cactus'
FAMILIES = {'planks': 'oak', 'door': 'oak', 'trapdoor': 'birch'}
EXPECTED = {'planks': 48, 'door': 20, 'trapdoor': 23}
BLOOM = 'bloomingnature'
CHIP = 'chipped'
TABLE = 'data/chipped/recipe/carpenters_table.json'


def refpath(ref, folder, ext='json', default='minecraft'):
    namespace, _, path = ref.rpartition(':')
    return f'assets/{namespace or default}/{folder}/{path}.{ext}'


def color_key(rgb):
    r, g, b = rgb
    return (2126*r + 7152*g + 722*b, rgb)


def read_image(jar, path):
    with Image.open(BytesIO(jar.read(path))) as image:
        assert getattr(image, 'n_frames', 1) == 1, path
        return image.convert('RGBA')


class Jar:
    def __init__(self, path):
        self.zip = ZipFile(path)
        self.names = set(self.zip.namelist())

    def read(self, path):
        return self.zip.read(path)

    def obj(self, path):
        return json.loads(self.read(path))


@dataclass
class Graph:
    state: str
    item: str
    state_count: int = 0
    state_sha256: str = ''
    loader: str | None = None
    models: dict = field(default_factory=dict)
    textures: dict = field(default_factory=lambda: defaultdict(set))

    def serialize(self):
        return dict(blockstate=self.state, item_model=self.item if self.item in self.models else None,
                    state_entries=self.state_count, blockstate_sha256=self.state_sha256,
                    loader=self.loader, models=self.models,
                    texture_roles={p: sorted(roles) for p, roles in sorted(self.textures.items())})


def model_graph(jar, ns, name):
    graph = Graph(f'assets/{ns}/blockstates/{name}.json', f'assets/{ns}/models/item/{name}.json')
    state_bytes = jar.read(graph.state)
    state = json.loads(state_bytes)
    graph.state_sha256 = sha256(state_bytes).hexdigest()
    graph.loader = state.get('athena:loader')

    def texture(ref, role):
        if ref.startswith('#'):
            return
        path = refpath(ref, 'textures', 'png')
        if path not in jar.names and path.startswith(f'assets/{ns}/'):
            raise ValueError(f'missing texture {path} for {role}')
        graph.textures[path].add(role)

    def model(path):
        if path in graph.models:
            return
        content = jar.read(path)
        d = json.loads(content)
        parent = d.get('parent')
        graph.models[path] = dict(parent=parent, texture_slots=d.get('textures', {}), sha256=sha256(content).hexdigest())
        for key, ref in d.get('textures', {}).items():
            texture(ref, f'{path}#{key}')
        if parent and (p := refpath(parent, 'models')) in jar.names:
            model(p)

    def walk(node):
        if isinstance(node, list):
            for n in node:
                walk(n)
        if isinstance(node, dict):
            if isinstance(node.get('model'), str):
                model(refpath(node['model'], 'models'))
            for n in node.values():
                walk(n)

    walk(state)
    graph.state_count = len(state.get('variants', state.get('multipart', [])))
    for key, ref in state.get('ctm_textures', {}).items():
        texture(ref, f'{graph.state}#ctm_textures.{key}')
    if graph.item in jar.names:
        model(graph.item)
    return graph


def tags_for(jar, identifier):
    namespace, name = identifier.split(':')
    out = []
    for path in sorted(jar.names):
        m = re.fullmatch(r'data/([^/]+)/tags/(block|item)/(.+)\.json', path)
        if not m:
            continue
        tag_ns, kind, tag = m.groups()
        values = [x.get('id') if isinstance(x, dict) else x for x in jar.obj(path)['values']]
        if identifier in values or (namespace == 'minecraft' and name in values):
            out.append(f'{kind}#{tag_ns}:{tag}')
    return out


def family_index(jar, family, preferred):
    patterns = defaultdict(dict)
    tagged_blocks = set()
    for path in sorted(jar.names):
        m = re.fullmatch(fr'data/chipped/tags/item/(.+)_{family}\.json', path)
        if not m:
            continue
        wood = m[1]
        item_tag = jar.obj(path)['values']
        block_tag = jar.obj(path.replace('/tags/item/', '/tags/block/'))['values']
        assert set(item_tag) == set(block_tag), path
        for ref in item_tag:
            if not ref.startswith('chipped:'):
                continue
            name = ref.split(':')[1]
            assert name.count(f'{wood}_{family}') == 1, ref
            template = name.replace(f'{wood}_{family}', f'WOOD_{family}')
            patterns[template][wood] = ref
            tagged_blocks.add(name)
    state_names = {p.rsplit('/', 1)[-1][:-5] for p in jar.names
                   if p.startswith('assets/chipped/blockstates/')
                   and re.search(fr'_{family}(?:_[^/]*)?\.json$', p)}
    assert tagged_blocks == state_names, (family, tagged_blocks ^ state_names)
    assert len(patterns) == EXPECTED[family], (family, len(patterns))
    for template, by_species in sorted(patterns.items()):
        wood = preferred if preferred in by_species else sorted(by_species)[0]
        yield template.replace(f'WOOD_{family}', f'cactus_{family}'), wood, by_species


def sha_file(path):
    with path.open('rb') as file:
        return sha512(file.read()).hexdigest()


def find_jars(lock, roots):
    jars, missing = {}, []
    for row in lock['files']:
        name = Path(row['path']).name
        if not row['path'].startswith('mods/') or not name.endswith('.jar'):
            continue
        matches = [root / name for root in roots]
        local = next((p for p in matches if p.is_file() and sha_file(p) == row['hashes']['sha512']), None)
        if local is None:
            missing.append(name)
        else:
            jars[row['slug']] = (row['path'], row['hashes']['sha512'], local)
    if missing:
        raise SystemExit(f'Missing exact locked JARs: {missing}. Add --mods directories.')
    return jars


def swatches(images):
    return sorted({px[:3] for image in images for px in image.get_flattened_data() if px[3]}, key=color_key)


def lut_for(images, palette):
    colors = swatches(images)
    # Keep rare highlights/shadows: rank each distinct visible colour once, not each pixel.
    # Round to the closest target swatch on the nondecreasing, exact target ramp.
    n = len(colors) - 1
    k = len(palette) - 1
    return {rgb: palette[(2 * i * k + n) // (2 * n) if n else k // 2] for i, rgb in enumerate(colors)}


def hex_rgb(rgb):
    return ''.join(f'{x:02x}' for x in rgb)


@dataclass
class Sample:
    label: str
    base: Image.Image
    template: Image.Image
    result: Image.Image


def comparison(samples):
    width, row_h = 624, 78
    chart = Image.new('RGB', (width, 90 + row_h * len(samples)), '#1e2227')
    d = ImageDraw.Draw(chart)
    d.text((21, 16), 'SALTIMBOCCA / BLOOMINGNATURE CACTUS', fill='#efe7c5', font_size=21)
    d.text((21, 47), 'Chipped 4.0.2  /  original geometry, cactus colours', fill='#c2c6c9', font_size=13)
    for x, text in [(344, 'Base'), (432, 'Chipped'), (525, 'Result')]:
        d.text((x, 72), text, fill='#d7d8d9', font_size=13)
    for i, row in enumerate(samples):
        y = 90 + i * row_h
        d.rectangle((12, y + 2, width - 12, y + row_h - 4), fill='#292e34' if i % 2 else '#32383e')
        d.text((25, y + 26), row.label, fill='#ece9df', font_size=14)
        for x, im in zip((333, 426, 519), (row.base, row.template, row.result)):
            factor = max(1, 56 // max(im.size))
            zoom = im.resize(tuple(n * factor for n in im.size), Image.Resampling.NEAREST)
            for sy in range(0, 56, 7):
                for sx in range(0, 56, 7):
                    d.rectangle((x+sx, y+8+sy, x+sx+6, y+14+sy),
                                fill='#535c63' if (sx+sy)//7 % 2 else '#737c80')
            chart.paste(zoom, (x+(56-zoom.width)//2, y+8+(56-zoom.height)//2), zoom)
    chart.save(HERE / 'comparison.png')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mods', action='append', required=True, type=Path,
                        help='Directory containing lock-named JARs; repeat as needed')
    args = parser.parse_args()
    pack = HERE.parents[2] / 'pack'
    lock = json.loads((pack / 'lock.json').read_text())
    assert lock['minecraft'] == '1.21.1'
    jars = find_jars(lock, args.mods)
    selected = ('lets-do-bloomingnature', 'chipped', 'every-compat', 'stone-zone', 'athena-ctm')
    sources = {}
    for slug in selected:
        path, digest, local = jars[slug]
        sources[slug] = dict(lock_path=path, sha512=digest)
        assert local.is_file()
    b, c = (Jar(jars[slug][2]) for slug in selected[:2])
    assert c.obj('fabric.mod.json')['version'] == '4.0.2'
    assert b.obj('fabric.mod.json')['id'] == BLOOM
    assert Jar(jars['every-compat'][2]).obj('fabric.mod.json')['id'] == 'everycomp'
    assert Jar(jars['stone-zone'][2]).obj('fabric.mod.json')['id'] == 'stonezone'
    workbench = {ref['tag'] for ref in c.obj(TABLE)['ingredients']}
    existing = set()
    for _, _, local in jars.values():
        with ZipFile(local) as jar:
            names = jar.namelist()
            existing.update(names)
            if 'fabric.mod.json' in names:
                assert NS.encode() not in jar.read('fabric.mod.json'), local
    assert not any(p.startswith((f'assets/{NS}/', f'data/{NS}/')) for p in existing)
    assert not any(f'/{NS}/' in p.as_posix() for p in (pack / 'chipped-brick-wool').rglob('*'))

    runtime_path = HERE / 'runtime-coverage.txt'
    runtime_coverage = {}
    if runtime_path.is_file():
        evidence = runtime_path.read_text()
        assert '[STDOUT]: CACTUS-AUDIT DONE' in evidence
        assert f'CACTUS-AUDIT namespace={NS} relevant_ids=[]' in evidence
        runtime_coverage = {name: int(count) for name, count in re.findall(
            r'^CACTUS-AUDIT base=(bloomingnature:cactus_\w+) registered=true recipes=.* alternatives=(\d+)',
            evidence, re.M)}

    output_root = HERE / 'generated'
    entries, base_entries, written, samples = [], [], {}, {}
    variant_signatures = {}
    family_counts = defaultdict(Counter)
    shared_pixels = defaultdict(list)
    sample_ids = {
        'cross_laced_cactus_planks': ('Cross-laced planks / face',),
        'herringbone_cactus_planks': ('Herringbone planks / weighted face',),
        'cornered_cactus_planks': ('Cornered planks / Athena centre',),
        'barred_cactus_door': ('Barred door / upper', 'Barred door / lower', 'Barred door / inventory'),
        'airy_cactus_trapdoor': ('Airy trapdoor / open, top and bottom',),
        'classic_cactus_trapdoor': ('Classic trapdoor / open, top and bottom',),
    }
    for base_path in sorted(b.names):
        m = re.fullmatch(r'assets/bloomingnature/blockstates/(cactus_[^/]+)\.json', base_path)
        if not m:
            continue
        name = m[1]
        family = name.removeprefix('cactus_')
        identifier = f'{BLOOM}:{name}'
        graph = model_graph(b, BLOOM, name)
        original_recipe = f'data/{BLOOM}/recipe/{name}.json'
        original_tags = tags_for(b, identifier)
        base = dict(source_mod_id=BLOOM, source_block_id=identifier, source_models=graph.serialize(),
                    source_tags=original_tags, source_recipe=original_recipe if original_recipe in b.names else None,
                    source_recipe_group=b.obj(original_recipe).get('group') if original_recipe in b.names else None,
                    runtime_coverage=(dict(status='verified_in_local_fabric_probe', workbench_alternatives=runtime_coverage[identifier],
                                           evidence=runtime_path.name) if identifier in runtime_coverage else
                                      dict(status='not_probed')))
        if family not in FAMILIES:
            base.update(chipped_template_block_id=None, candidate_output_id=None, status='no_matching_family',
                        reason='No corresponding Chipped material family in the locked block/item tag and blockstate index.')
            if family == 'window':
                pane_tags = c.obj('data/chipped/tags/item/glass_pane.json')['values']
                base.update(status='blocked_role_mismatch', reason=(
                    'Chipped plain glass pane variants lack the BloomingNature vertical part=0..3 interface: '
                    'main, top, middle and bottom glazing faces plus the wood edge. Athena pane CTM roles '
                    'describe tiled connectivity, not those vertical parts; colour mapping cannot add them.'),
                    nearest_chipped_family='chipped:glass_pane', nearest_recipe='data/chipped/recipe/glassblower.json',
                    nearest_templates={ref: model_graph(c, CHIP, ref.split(':')[1]).serialize()
                                       for ref in pane_tags if ref.startswith('chipped:')})
            base_entries.append(base)
            continue
        base.update(status='matching_family', reason='Matched locked Chipped blockstate geometry and complete texture graph.')
        base_entries.append(base)
        block_pal = swatches([read_image(b, p) for p in graph.textures if '/textures/block/' in p])
        item_pal = swatches([read_image(b, p) for p in graph.textures if '/textures/item/' in p])
        base['target_palettes_rgb_hex'] = dict(block=[hex_rgb(p) for p in block_pal], item=[hex_rgb(p) for p in item_pal])
        for candidate, wood, by_species in family_index(c, family, FAMILIES[family]):
            ref = by_species[wood]
            ref_name = ref.split(':')[1]
            tag = f'chipped:{wood}_{family}'
            assert tag in workbench
            template_graph = model_graph(c, CHIP, ref_name)
            assert template_graph.loader in (None, 'athena:ctm'), ref
            assert template_graph.item in template_graph.models and template_graph.textures, ref
            assert template_graph.state_count == ({'door': 32, 'trapdoor': 16}.get(family, 1)), ref
            assert len(template_graph.models) == {'door': 9, 'trapdoor': 4}.get(family, len(template_graph.models)), ref
            assert all(p in c.names and p + '.mcmeta' not in c.names for p in template_graph.textures), ref
            images = {p: read_image(c, p) for p in sorted(template_graph.textures)}
            def cohort(p):
                return 'item' if '/textures/item/' in p else 'block'
            palettes = {'block': block_pal, 'item': item_pal}
            maps = {k: lut_for([im for p, im in images.items() if cohort(p) == k], palettes[k])
                    for k in set(map(cohort, images))}
            texture_entries, fingerprint = [], []
            for path, im in images.items():
                mapping = maps[cohort(path)]
                pixels = [(mapping[px[:3]] + (px[3],)) if px[3] else px for px in im.get_flattened_data()]
                out = Image.new('RGBA', im.size)
                out.putdata(pixels)
                suffix = path.split('/textures/', 1)[1].replace(f'{wood}_{family}', f'cactus_{family}')
                kind, file = suffix.split('/', 1)
                asset = f'assets/{NS}/textures/{kind}/{candidate}/{file}'
                assert asset not in existing and asset not in written, asset
                target = output_root / asset
                target.parent.mkdir(parents=True, exist_ok=True)
                out.save(target, optimize=True)
                with Image.open(target) as png:
                    src_rgba = im.get_flattened_data()
                    assert png.mode == 'RGBA' and png.size == im.size
                    assert png.getchannel('A').tobytes() == im.getchannel('A').tobytes(), asset
                    for sx, dx in zip(src_rgba, png.get_flattened_data(), strict=True):
                        assert dx == (mapping[sx[:3]] + (sx[3],) if sx[3] else sx), asset
                    assert set(swatches([png])).issubset(palettes[cohort(path)])
                pixel_hash = sha256(str(out.size).encode() + out.tobytes()).hexdigest()
                shared_pixels[pixel_hash].append(asset)
                fingerprint.append(pixel_hash)
                written[asset] = sha256(target.read_bytes()).hexdigest()
                roles = sorted(template_graph.textures[path])
                texture_entries.append(dict(template_png=path, output_png=asset, palette=cohort(path), roles=roles,
                                            size=im.size, sha256=written[asset], pixel_sha256=pixel_hash,
                                            template_png_sha256=sha256(c.read(path)).hexdigest(),
                                            alpha_sha256=sha256(im.getchannel('A').tobytes()).hexdigest()))
                if candidate in sample_ids:
                    position = None
                    if candidate == 'barred_cactus_door':
                        position = 2 if kind == 'item' else 0 if '_top' in path else 1
                    elif candidate == 'cornered_cactus_planks':
                        position = 0 if any(r.endswith('.center') for r in roles) else None
                    elif candidate != 'herringbone_cactus_planks' or candidate not in samples:
                        position = 0
                    if position is not None:
                        base_png = ('assets/bloomingnature/textures/item/cactus_door.png' if kind == 'item' else
                                    f'assets/bloomingnature/textures/block/cactus_{family}' +
                                    (('_top' if position == 0 else '_bottom') if family == 'door' else '') + '.png')
                        samples.setdefault(candidate, {})[position] = Sample(sample_ids[candidate][position], read_image(b, base_png), im, out)
            signature = (family, tuple(sorted(fingerprint)))
            assert signature not in variant_signatures, (candidate, variant_signatures.get(signature))
            variant_signatures[signature] = candidate
            family_counts[family].update(variants=1, pngs=len(texture_entries), connected=int(bool(template_graph.loader)))
            entries.append(dict(source_mod_id=BLOOM, source_block_id=identifier, chipped_template_block_id=ref,
                                alternate_same_named_templates=sorted(set(by_species.values()) - {ref}),
                                candidate_output_id=f'{NS}:{candidate}', status='generated_assets_only',
                                reason='All original model-referenced Chipped texture roles recoloured; no block registration.',
                                template_models=template_graph.serialize(), template_family_tag=tag,
                                template_direct_tags=tags_for(c, ref),
                                template_workbench_recipe=TABLE, candidate_family_tag=f'{NS}:cactus_{family}',
                                candidate_workbench_group=f'chipped:carpenters_table / #{NS}:cactus_{family}',
                                lut_rgb_hex={k: {hex_rgb(s): hex_rgb(d) for s, d in lut.items()} for k, lut in sorted(maps.items())},
                                textures=texture_entries))

    assert len({r['candidate_output_id'] for r in entries}) == len(entries)
    actual = {p.relative_to(output_root).as_posix() for p in output_root.rglob('*') if p.is_file()}
    assert actual == set(written), ('unexpected/missing files', sorted(actual ^ set(written)))
    assert set(samples) == set(sample_ids) and all(len(samples[k]) == len(v) for k, v in sample_ids.items())
    comparison([samples[k][i] for k, labels in sample_ids.items() for i in range(len(labels))])
    duplicates = [paths for paths in shared_pixels.values() if len(paths) > 1]
    manifest = dict(schema_version=1, minecraft=lock['minecraft'], pack_version=lock['version'],
                    artifact_root='generated', locked_jars=sources, static_collision_jars=len(jars),
                    palette_mapping='Per variant, sort distinct visible RGB by integer Rec.709 lightness and RGB tie-break; '
                                    'map each rank to the nearest rank in the target exact RGB ramp. One LUT for all block roles '
                                    '(including CTM or both door halves) and, where applicable, one more for the door item. '
                                    'All alpha and RGB of fully transparent pixels are unchanged.',
                    coverage_evidence=runtime_path.name if runtime_coverage else None,
                    candidate_runtime_status='not registered or client-render-tested; asset experiment only',
                    counts=dict(base_blocks=len(base_entries), generated_variants=len(entries), pngs=len(written),
                                connected_variants=sum(x['connected'] for x in family_counts.values()),
                                blocked_role_mismatch=sum(x['status'] == 'blocked_role_mismatch' for x in base_entries),
                                no_matching_family=sum(x['status'] == 'no_matching_family' for x in base_entries),
                                by_family=dict(family_counts), exact_duplicate_variant_sets=0,
                                identical_individual_png_pixel_groups=len(duplicates)),
                    repeated_role_pixels=duplicates, bases=base_entries, variants=entries)
    (HERE / 'manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    print(json.dumps(manifest['counts'], indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
