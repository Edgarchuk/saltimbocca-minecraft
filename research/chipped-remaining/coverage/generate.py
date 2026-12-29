"""Build deterministic, research-only Chipped model/PNG assets from verified JARs."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import cache
from io import BytesIO
import hashlib
import json
from pathlib import Path
import re
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
NS = 'saltimbocca_chipped_coverage'
CLIENT_SHA1 = '30c73b1c5da787909b2f73340419fdf13b9def88'


def expand(pattern):
    m = re.search(r'\{([^}]+)\}', pattern)
    if m is None:
        yield pattern
    else:
        for name in m[1].split(','):
            yield from expand(pattern[:m.start()] + name + pattern[m.end():])


def jbytes(obj):
    return (json.dumps(obj, indent=2, sort_keys=True) + '\n').encode()


def asset(kind, ref):
    ns, name = ref.split(':', 1) if ':' in ref else ('minecraft', ref)
    return f'assets/{ns}/{kind}/{name}' + ('.png' if kind == 'textures' else '.json')


def digest(value):
    return hashlib.sha256(value).hexdigest()


@dataclass(frozen=True)
class Archive:
    zip: ZipFile
    members: frozenset[str]

    @classmethod
    def open(cls, path):
        jar = ZipFile(path)
        return cls(jar, frozenset(jar.namelist()))

    def json(self, member):
        return json.loads(self.zip.read(member))

    @cache
    def image(self, member):
        return Image.open(BytesIO(self.zip.read(member))).convert('RGBA')


@dataclass(frozen=True)
class Target:
    id: str
    group: str
    mode: str
    reason: str


@dataclass
class Layout:
    state_path: str
    state: dict
    models: dict[str, dict]
    roles: dict[str, set[str]]  # texture reference -> exact model / Athena sockets


@dataclass(frozen=True)
class Recipe:
    id: str
    count: int
    reversible: bool
    results: tuple[str, ...]


def lookup(layout, suffix):
    return sorted(ref for ref, roles in layout.roles.items() if any(r.endswith(suffix) for r in roles))


def layout(jar, block_id, item=True):
    ns, key = block_id.split(':')
    state_path = asset('blockstates', block_id)
    state = jar.json(state_path)
    models = {}
    roles = defaultdict(set)

    def add_model(ref):
        p = asset('models', ref)
        if p in models or p not in jar.members:
            return
        entry = models[p] = jar.json(p)
        if 'parent' in entry:
            add_model(entry['parent'])
        for slot, tex in entry.get('textures', {}).items():
            if not tex.startswith('#'):
                roles[tex].add(f'{p}#{slot}')

    def collect(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == 'model':
                    add_model(v)
                else:
                    collect(v)
        if isinstance(node, list):
            for v in node:
                collect(v)

    collect(state)
    if item:
        add_model(f'{ns}:item/{key}')
    for slot, tex in state.get('ctm_textures', {}).items():
        roles[tex].add(f'{state_path}#ctm_textures.{slot}')
    return Layout(state_path, state, models, roles)


def tagged_by(jar, block_id):
    return sorted(p for p in jar.members if re.fullmatch(r'data/[^/]+/tags/(?:block|item)/.+\.json', p)
                  and block_id in jar.json(p).get('values', []))


def describe(layout_):
    return {
        'blockstate': layout_.state_path,
        'state_keys': sorted(layout_.state),
        'variants': list(layout_.state.get('variants', {})),
        'multipart_count': len(layout_.state.get('multipart', [])),
        'athena_loader': layout_.state.get('athena:loader'),
        'models': {p: m.get('parent') for p, m in sorted(layout_.models.items())},
        'textures': [{'path': asset('textures', ref), 'roles': sorted(roles)}
                     for ref, roles in sorted(layout_.roles.items())],
    }


def rgb_colors(images):
    return {p[:3] for im in images for p in im.get_flattened_data() if p[3]}


def tone(rgb):
    return 2126 * rgb[0] + 7152 * rgb[1] + 722 * rgb[2]


def moss(rgb, target=False):
    r, g, b = rgb
    return (g * 100 >= (83 if target else 104) * r and b * 100 <= (76 if target else 90) * g)


def ramp(source, target):
    ordered = sorted(source, key=lambda rgb: (tone(rgb), rgb))
    colors = sorted(target, key=lambda rgb: (tone(rgb), rgb))
    if not colors and ordered:
        raise ValueError('Missing target palette component')
    return {v: colors[round(i * (len(colors) - 1) / max(1, len(ordered) - 1))]
            for i, v in enumerate(ordered)}


def apply(im, lut):
    out = Image.new('RGBA', im.size)
    expected = [(*lut[p[:3]], p[3]) if p[3] else p for p in im.get_flattened_data()]
    out.putdata(expected)
    buf = BytesIO()
    out.save(buf, format='PNG', optimize=True)
    png = buf.getvalue()
    with Image.open(BytesIO(png)) as check:
        assert check.size == im.size and check.mode == 'RGBA'
        assert check.getchannel('A').tobytes() == im.getchannel('A').tobytes()
        assert list(check.get_flattened_data()) == expected
    return out, png


def load_jars(snapshot, client_path):
    archives = {}
    entries = json.loads((ROOT / 'pack/lock.json').read_text())['files']
    for entry in entries:
        if 'server' not in entry['sides']:
            continue
        p = snapshot / entry['path']
        with p.open('rb') as f:
            if hashlib.file_digest(f, 'sha512').hexdigest() != entry['hashes']['sha512']:
                raise ValueError(f'Lock mismatch: {p}')
        archives[entry['slug']] = Archive.open(p)
    with client_path.open('rb') as f:
        if hashlib.file_digest(f, 'sha1').hexdigest() != CLIENT_SHA1:
            raise ValueError('Expected official vanilla 1.21.1 client JAR')
    return archives, Archive.open(client_path)


def runtime():
    bases, registry, recipes = {}, {}, defaultdict(list)
    lines = (HERE / 'runtime.log').read_text().splitlines()
    assert lines[-1] == 'COVERAGE-DONE'
    for line in lines[:-1]:
        kind, block_id, *rest = line.split(' ', 2)
        if kind == 'COVERAGE-RECIPE':
            rid, n, reverse, ids = rest[0].split(' ', 3)
            outputs = tuple(ids.split(',')) if ids else ()
            assert len(outputs) == len(set(outputs)) == int(n)
            recipes[block_id].append(Recipe(rid, int(n), reverse == 'true', outputs))
        else:
            (registry if kind == 'COVERAGE-REGISTRY' else bases)[block_id] = rest[0] == 'true'
    return bases, registry, recipes


def preview(samples):
    labels = ('Target base palette', 'Pinned Chipped', 'Recolored output')
    im = Image.new('RGB', (860, 64 + 82 * len(samples)), '#161d29')
    draw = ImageDraw.Draw(im)
    draw.text((14, 12), 'SALTIMBOCCA  /  CHIPPED RESIDUAL COVERAGE', fill='#fcf1d7', font_size=22)
    for j, label in enumerate(labels):
        draw.text((384 + j * 153, 44), label, fill='#b9c9df', font_size=14)
    for i, (name, pattern, src, template, output) in enumerate(samples):
        y = 62 + i * 82
        draw.rectangle((8, y, 850, y + 78), fill=('#202938' if i % 2 == 0 else '#1b2331'))
        draw.text((16, y + 15), name, fill='#fcf1d7', font_size=16)
        draw.text((16, y + 42), pattern, fill='#b9c9df', font_size=13)
        for j, tile in enumerate((src, template, output)):
            x = 420 + j * 153
            for u in range(8):
                for v in range(8):
                    draw.rectangle((x+u*8, y+7+v*8, x+u*8+7, y+14+v*8), fill=('#6e7380' if (u+v)%2 else '#414a5d'))
            up = tile.resize((64, 64), Image.Resampling.NEAREST)
            im.paste(up, (x, y + 7), up)
    im.save(HERE / 'comparison.png')


def main(snapshot, client_path):
    jars, client = load_jars(snapshot, client_path)
    chipped = jars['chipped']
    bases, registry, recipes = runtime()
    lookup_jar = {}
    for jar in [client, *jars.values()]:
        for member in jar.members:
            if re.fullmatch(r'assets/[^/]+/blockstates/[^/]+\.json', member):
                _, ns, _, name = member.split('/')
                lookup_jar.setdefault(f'{ns}:{name[:-5]}', jar)
    existing = set(registry) | set(bases) | set(lookup_jar)
    workbench = {}
    for p in sorted(chipped.members):
        if re.fullmatch(r'data/chipped/recipe/[^/]+\.json', p):
            data = chipped.json(p)
            if data.get('type') == 'chipped:workbench':
                for e in data['ingredients']:
                    if e.get('tag', '').startswith('chipped:'):
                        workbench[e['tag'].split(':')[1]] = 'chipped:' + Path(p).stem
    asset_data: dict[str, bytes] = {}
    results = []
    candidates = set()
    unique_ids = []
    samples = []
    sample_ids = {'meadow:alpine_birch_log','lilis_pottery:blue_clay','bloomingnature:cobbled_slate',
                  'meadow:mossy_cobbled_limestone','bloomingnature:fen_moss','beachparty:wet_hay_block',
                  'alpinewhispers:alpine_gneiss','witcher_rpg:steel_block','witcher_rpg:raw_silver_block',
                  'dustydecorations:cerulean_seaglass','dustydecorations:cerulean_seaglass_pane'}

    configs = json.loads((HERE / 'targets.json').read_text())
    targets = [Target(block_id, entry['group'], entry['mode'], entry['reason'])
               for entry in configs for pat in entry['ids'] for block_id in expand(pat)]
    for target in targets:
        assert target.id not in candidates
        candidates.add(target.id)
        base_ns, base_key = target.id.split(':')
        jar = lookup_jar[target.id]
        base = layout(jar, target.id, item=False)
        assert bases[target.id] and not recipes[target.id], f'No verified residual gap: {target.id}'
        tagpath = f'data/chipped/tags/item/{target.group}.json'
        ids = [v for v in chipped.json(tagpath)['values'] if v.startswith('chipped:')]
        assert len(ids) == len(set(ids)) and ids
        templates = {ref: layout(chipped, ref) for ref in ids}
        group_root = f'{base_ns}/{base_key}'
        outline = {
            'source_block': target.id, 'status': 'generated_assets', 'reason': target.reason,
            'runtime_base': 'registered with item; no matching Chipped workbench recipe',
            'source_assets': describe(base), 'source_direct_tags_in_owner_jar': tagged_by(jar, target.id),
            'reference_tag': '#chipped:' + target.group,
            'reference_item_tag_file': tagpath, 'workbench': workbench[target.group],
            'candidate_item_tag': f'#{NS}:{group_root}', 'variants': [],
        }
        results.append(outline)

        def teximg(ref, owner):
            p = asset('textures', ref)
            return (owner if p in owner.members else client).image(p)

        # All template CTM tiles and shared model sockets join the same ramp by role.
        roles = defaultdict(set)
        for plan in templates.values():
            for ref, sockets in plan.roles.items():
                roles[ref].update(sockets)
        sources = {ref: teximg(ref, chipped) for ref in roles}
        target_sources = {}
        if target.mode == 'column':
            for role in ('end', 'side'):
                choices = lookup(base, '#' + role)
                assert len(choices) == 1, (target.id, role, choices)
                target_sources[role] = choices
        elif target.mode == 'glass' and target.group.endswith('_pane'):
            for role in ('edge', 'pane'):
                choices = lookup(base, '#' + role)
                assert len(choices) == 1, (target.id, role, choices)
                target_sources[role] = choices
        else:
            assert lookup(base, '#all'), (target.id, base)
            target_sources['all'] = lookup(base, '#all')
        palettes = {role: rgb_colors(teximg(ref, jar) for ref in refs) for role, refs in target_sources.items()}
        assert all(len(pal) >= 3 for pal in palettes.values()), target.id
        outline['palette_sources'] = {role: [asset('textures', ref) for ref in refs]
                                      for role, refs in target_sources.items()}

        def category(ref):
            if target.mode == 'column':
                sockets = {slot.rsplit('#', 1)[1] for slot in roles[ref]} - {'particle', 'layer0'}
                assert len(sockets) == 1 and sockets <= {'end', 'side'}, (ref, sockets)
                return next(iter(sockets))
            if target.group.endswith('_pane'):
                return 'edge' if any(slot.endswith('#edge') for slot in roles[ref]) else 'pane'
            return 'all'

        lookups = {}
        for role, pal in palettes.items():
            source = rgb_colors(im for ref, im in sources.items() if category(ref) == role)
            if target.mode == 'moss':
                lut = {}
                for component in (False, True):
                    lut.update(ramp({p for p in source if moss(p) == component},
                                    {p for p in pal if moss(p, True) == component}))
            else:
                lut = ramp(source, pal)
            assert set(lut.values()) <= pal
            lookups[role] = lut
        outline['palette_sizes'] = {role: len(pal) for role, pal in palettes.items()}
        if target.mode == 'moss':
            outline['target_moss_rgb'] = [list(p) for p in sorted(palettes['all']) if moss(p, True)]

        # Alias byte-identical textures only inside this material, never duplicate files.
        image_index, tex_out, image_hashes = {}, {}, {}
        picked = False
        for ref, im in sorted(sources.items()):
            role = category(ref)
            out, png = apply(im, lookups[role])
            hash_ = image_hashes[ref] = digest(png)
            path = f'{NS}:block/{group_root}/{ref.replace(":block/", "/")}'
            original = asset('textures', ref)
            owner = chipped if original in chipped.members else client
            meta = owner.zip.read(original + '.mcmeta') if original + '.mcmeta' in owner.members else b''
            alias = image_index.setdefault((hash_, meta), path)
            tex_out[ref] = alias
            output_path = asset('textures', alias)
            asset_data[output_path] = png
            if meta:
                asset_data[output_path + '.mcmeta'] = meta
            if target.id in sample_ids and not picked and '/ctm/' not in ref and ref.startswith('chipped:') and im.size == (16, 16):
                picked = True
                source = teximg(target_sources[role][0], jar)
                samples.append((target.id, ref.split('/')[-1], source, im, out))

        fingerprints = {}
        for template_id, plan in templates.items():
            key = template_id.split(':')[1]
            out_key = f'{key.replace(target.group, base_key, 1)}' if target.group in key else f'{key}__{base_key}'
            output_id = f'{NS}:{out_key}'
            item_model = f'assets/chipped/models/item/{key}.json'
            model_out = {p: (f'{NS}:item/{out_key}' if p == item_model else
                             f'{NS}:block/{group_root}/{p.removeprefix("assets/chipped/models/block/")[:-5]}')
                         for p in plan.models}
            assert all(p.startswith('assets/chipped/models/block/') or p == item_model for p in plan.models)

            def rewrite(node):
                if isinstance(node, dict):
                    return {k: rewrite(v) for k, v in node.items()}
                if isinstance(node, list):
                    return [rewrite(v) for v in node]
                if isinstance(node, str) and node in tex_out:
                    return tex_out[node]
                if isinstance(node, str) and not node.startswith('#'):
                    return model_out.get(asset('models', node), node)
                return node

            row = {'chipped_template_block': template_id, 'candidate_output': output_id,
                   'template_assets': describe(plan), 'status': 'generated_assets',
                   'textures': [{'original': asset('textures', t), 'path': asset('textures', tex_out[t]),
                                 'roles': sorted(rs), 'palette_role': category(t), 'png_sha256': image_hashes[t]}
                                for t, rs in sorted(plan.roles.items())]}
            outline['variants'].append(row)
            # Canonicalize model names for duplicate-block detection; keep exact UV, states, loader, and socket content.
            sorted_models = sorted(plan.models)
            canonical = {ref: f'model:{sorted_models.index(p)}' for p, ref in model_out.items()}
            canonical.update({tex_out[t]: image_hashes[t] for t in plan.roles})

            def normalized(node):
                if isinstance(node, dict):
                    return {k: normalized(v) for k, v in node.items()}
                if isinstance(node, list):
                    return [normalized(v) for v in node]
                return canonical.get(node, node) if isinstance(node, str) else node

            state = rewrite(plan.state)
            model_json = {p: rewrite(plan.models[p]) for p in sorted_models}
            signature = digest(jbytes([normalized(state), [normalized(m) for m in model_json.values()]]))
            previous = fingerprints.setdefault(signature, output_id)
            if previous != output_id:
                row.update(status='duplicate_not_packaged', duplicate_of=previous,
                           reason='Exact same role textures and canonical model/state graph after color mapping')
                continue
            assert output_id not in existing
            existing.add(output_id)
            unique_ids.append(output_id)
            op = asset('blockstates', output_id)
            asset_data[op] = jbytes(state)
            row['blockstate'] = op
            row['models'] = [asset('models', model_out[p]) for p in sorted_models]
            for p, model in model_json.items():
                path = asset('models', model_out[p])
                content = jbytes(model)
                assert path not in asset_data or asset_data[path] == content, path
                asset_data[path] = content

    from report import add_coverage
    add_coverage(results, candidates, bases, registry, recipes, lookup_jar, layout, describe)
    used = {t['path'] for family in results for variant in family.get('variants', [])
            if variant['status'] == 'generated_assets' for t in variant['textures']}
    asset_data = {p: b for p, b in asset_data.items() if '/textures/' not in p or p.removesuffix('.mcmeta') in used}
    counts = dict(Counter(f['status'] for f in results))
    variants = Counter(v['status'] for f in results for v in f.get('variants', []) if 'status' in v)
    pack_path = HERE / 'generated-assets.zip'
    with ZipFile(pack_path, 'w', compression=ZIP_DEFLATED) as out:
        for p, b in sorted(asset_data.items()):
            assert p.startswith(f'assets/{NS}/') and p == p.lower()
            info = ZipInfo(p, date_time=(1980, 1, 1, 0, 0, 0))
            out.writestr(info, b, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(pack_path) as check:
        assert check.testzip() is None and set(check.namelist()) == set(asset_data)
        paths = frozenset(check.namelist())
        assert len(check.namelist()) == len(paths)
        assert all(asset('blockstates', v) in paths for v in unique_ids)
        for p in paths:
            if not p.endswith('.json'):
                continue
            payload = json.loads(check.read(p))
            for k, kind in (('model', 'models'), ('parent', 'models'), ('textures', 'textures'), ('ctm_textures', 'textures')):
                def refs(node):
                    if isinstance(node, dict):
                        for key, value in node.items():
                            if key == k:
                                yield from (value.values() if isinstance(value, dict) else [value])
                            else:
                                yield from refs(value)
                    elif isinstance(node, list):
                        for child in node:
                            yield from refs(child)
                for ref in refs(payload):
                    if ref.startswith('#'):
                        continue
                    dest = asset(kind, ref)
                    allowed = paths if ref.startswith(f'{NS}:') else client.members
                    assert dest in allowed, (p, k, dest)
    assert set(unique_ids).isdisjoint(registry)
    preview(samples)
    manifest = {
        'minecraft': '1.21.1', 'loader': 'Fabric', 'chipped': '4.0.2',
        'runtime_evidence': ['runtime.log', '../../../dist/research/everycompat-chipped-probe.log'],
        'pattern_palette_method': 'Deterministic RGB luminance-rank lookup per material and column/edge role, shared across all connected tiles; moss split by source and target RGB chroma; zero-alpha RGB unchanged.',
        'vanilla_client_artifact_sha1': CLIENT_SHA1,
        'unverified': ['Client rendering; cutout/translucent layer registration; palette appearance in world and inventory', 'Athena runtime connected/pillar/giant behavior with new registry IDs', 'Variant class behavior, loot, drops, exclusivity and reversible workbench integration', 'Blocks outside probe-filter.txt and exact templates outside selected Chipped groups'],
        'lock_verification': 'verified-jars.tsv', 'client_render_tested': False,
        'asset_test_scope': 'PNG dimensions, exact alpha, index-wise RGB LUT, model and Athena roles, unique IDs and ZIP integrity; no new registry entries or recipes',
        'asset_archive': pack_path.name, 'archive_sha256': digest(pack_path.read_bytes()),
        'base_status_counts': counts, 'variant_status_counts': dict(variants),
        'png_count': len(used), 'archive_file_count': len(asset_data), 'records': sorted(results, key=lambda f: f['source_block']),
    }
    summary = {k: v for k, v in manifest.items() if k != 'records'}
    header = jbytes(summary).decode().rstrip()[:-2]
    records = ',\n'.join('    ' + json.dumps(row, sort_keys=True, separators=(',', ':')) for row in manifest['records'])
    (HERE / 'manifest.json').write_text(header + ',\n  "records": [\n' + records + '\n  ]\n}\n')
    print(counts, dict(variants), len(used), len(asset_data))


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
