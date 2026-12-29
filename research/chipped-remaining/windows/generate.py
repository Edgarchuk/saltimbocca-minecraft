#!/usr/bin/env python3
"""Audit locked glass patterns and generate Meadow cube proofs (never register blocks)."""
import argparse
from collections import Counter
from contextlib import ExitStack
from dataclasses import dataclass
from hashlib import file_digest, sha512
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
NS = 'saltimbocca_chipped_windows'
A = 'assets/'
END = 'meadow:block/ornate_glass_window_top'
REQUIRED = ('chipped', 'lets-do-meadow', 'every-compat', 'stone-zone',
            'lets-do-foundation', 'athena-ctm')


def read(jar, path):
    return json.loads(jar.read(path))


def asset(identifier, kind, ext='json'):
    mod, name = identifier.split(':')
    return f'{A}{mod}/{kind}/{name}.{ext}'


def state(identifier):
    return asset(identifier, 'blockstates')


def model(identifier):
    return asset(identifier, 'models')


def texture(identifier):
    return asset(identifier, 'textures', 'png')


def image(jar, path):
    with Image.open(BytesIO(jar.read(path))) as src:
        return src.convert('RGBA')


def pixels(im):
    return list(im.get_flattened_data())


def alpha(im):
    return dict(sorted(Counter(p[3] for p in pixels(im)).items()))


def luma(rgb):
    return (sum(x*y for x, y in zip(rgb, (2126, 7152, 722))), rgb)


def colors(images, opaque):
    return sorted({p[:3] for im in images for p in pixels(im)
                   if (p[3] == 255) == opaque}, key=luma)


def palette(images, target, material):
    mapping = {}
    for opaque in (False, True):
        source = colors(images, opaque)
        dest = colors([target], opaque)
        if not opaque:
            # Fixed swatches from each Meadow main face: four Chipped glass tones.
            dest = ([(11, 53, 166), (222, 143, 21), (255, 216, 52), (255, 249, 239)]
                    if material == 'artisan' else
                    [(12, 88, 4), (67, 124, 191), (204, 166, 166), (255, 250, 241)])
            assert len(source) == len(dest) and set(dest) <= set(colors([target], False))
        assert len(source) <= len(dest)
        ramp = [dest[round(i*(len(dest)-1)/max(1, len(source)-1))]
                for i in range(len(source))]
        for before, after in zip(source, ramp, strict=True):
            assert before not in mapping
            mapping[before] = after
    assert len(mapping) == len(set(mapping.values()))
    return mapping


def recolor(im, lut):
    result = Image.new('RGBA', im.size)
    result.putdata([(*lut[p[:3]], p[3]) for p in pixels(im)])
    return result


def verify_pixels(src, out, lut):
    assert src.size == out.size == (16, 16)
    assert src.getchannel('A').tobytes() == out.getchannel('A').tobytes()
    assert all(q[:3] == lut[p[:3]] and q[3] == p[3]
               for p, q in zip(pixels(src), pixels(out), strict=True))


def models_in(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == 'model':
                yield value
            else:
                yield from models_in(value)
    elif isinstance(node, list):
        for value in node:
            yield from models_in(value)


def describe(jar, identifier, names=None):
    bs_path = state(identifier)
    bs = read(jar, bs_path)
    mod, name = identifier.split(':')
    item = model(f'{mod}:item/{name}')
    referenced = sorted({model(m) for m in models_in(bs)})
    paths = set(referenced) | {item}
    if names is not None:
        prefix = model(f'{mod}:block/{name}_').removesuffix('.json')
        paths.update(p for p in names if p.startswith(prefix) and p.endswith('.json'))
    roles = {}
    for path in sorted(paths):
        obj = read(jar, path)
        roles[path] = {k: obj[k] for k in ('parent', 'textures') if k in obj}
        if 'elements' in obj:
            roles[path]['elements'] = obj['elements']
    return {'blockstate': bs_path, 'active_block_models': referenced,
            'item_model': item, 'models': roles, 'athena_loader': bs.get('athena:loader'),
            'ctm_textures': bs.get('ctm_textures', {})}


def family(jar, group):
    tags = [f'data/chipped/tags/{kind}/{group}.json' for kind in ('block', 'item')]
    contents = [read(jar, tag)['values'] for tag in tags]
    assert contents[0] == contents[1]
    return [v for v in contents[0] if v.startswith('chipped:')], tags


@dataclass(frozen=True)
class Row:
    label: str
    tiles: list[Image.Image | None]


def chart(rows):
    width, height = 770, 99 + 92*len(rows)
    im = Image.new('RGB', (width, height), '#182330')
    draw = ImageDraw.Draw(im)
    title = ImageFont.load_default(size=25)
    body = ImageFont.load_default(size=14)
    draw.text((22, 17), 'Meadow windows / Chipped pattern audit', font=title, fill='#f1edf3')
    draw.text((22, 51), 'Pixel samples on checkerboard; not in-game renders.', font=body, fill='#a9bbc9')
    for x, label in zip((282, 400, 518, 636), ('Meadow base', 'Chipped source', 'Draft result', 'Meadow role'), strict=True):
        draw.text((x, 77), label, font=body, fill='#d9e5ee')
    for i, row in enumerate(rows):
        y = 98 + i*92
        draw.rectangle((14, y, 755, y+84), fill='#223142' if i % 2 == 0 else '#1d2a39')
        draw.multiline_text((25, y+23), row.label, font=body, fill='#f1edf3', spacing=4)
        for x, tile in zip((282, 400, 518, 636), row.tiles, strict=True):
            if tile is None:
                draw.text((x, y+33), 'BLOCKED', font=body, fill='#edaa91')
                continue
            for u in range(4):
                for v in range(4):
                    xx, yy = x+u*16, y+10+v*16
                    draw.rectangle((xx, yy, xx+15, yy+15), fill=('#506174', '#8e9eac')[(u+v)%2])
            scaled = tile.resize((64, 64), Image.Resampling.NEAREST)
            im.paste(scaled, (x, y+10), scaled)
    return im


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mods', nargs='+', type=Path, help='read-only directories with lock-named JARs')
    cli.add_argument('--check', action='store_true', help='verify committed artifacts instead of writing')
    args = cli.parse_args()
    locked = json.loads((ROOT/'pack/lock.json').read_text())
    assert locked['minecraft'] == '1.21.1'
    jars, checked, missing, entries = {}, {}, [], set()
    with ExitStack() as stack:
        for entry in locked['files']:
            path, slug = entry['path'], entry['slug']
            if not path.startswith('mods/') or not path.endswith('.jar'):
                continue
            options = (directory/Path(path).name for directory in args.mods)
            local = next((p for p in options if p.is_file()), None)
            if local is None:
                missing.append(path)
                continue
            with local.open('rb') as f:
                digest = file_digest(f, sha512).hexdigest()
            assert digest == entry['hashes']['sha512'], f'not the locked JAR: {local}'
            with ZipFile(local) as z:
                entries.update(z.namelist())
            if slug in REQUIRED:
                jars[slug] = stack.enter_context(ZipFile(local))
                checked[slug] = {'path': path, 'sha512': digest}
        assert set(jars) == set(REQUIRED), f'missing required locked JARs: {set(REQUIRED)-set(jars)}'
        chipped, meadow = jars['chipped'], jars['lets-do-meadow']
        # Also check the already approved local mod, without changing it.
        entries.update(p.relative_to(ROOT/'pack/chipped-brick-wool/resources').as_posix()
                       for p in (ROOT/'pack/chipped-brick-wool/resources').rglob('*') if p.is_file())
        report = build(chipped, meadow, jars['every-compat'], jars['stone-zone'], entries, args.check)
        report['inputs'] = checked
        report['collision_scan'] = {'locked_mod_jars_checked': len([e for e in locked['files'] if e['path'].startswith('mods/') and e['path'].endswith('.jar')])-len(missing),
                                    'locked_mod_jars_unavailable': missing,
                                    'checked_approved_local_resources': True,
                                    'dynamic_registry_check': 'not run'}
        emit('manifest.json', (json.dumps(report, indent=2)+'\n').encode(), args.check)
        print(json.dumps(report['totals'], sort_keys=True))


def emit(name, data, check):
    p = HERE/name
    if check:
        assert p.read_bytes() == data, f'artifact mismatch: {p}'
    else:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)


def png(im):
    b = BytesIO()
    im.save(b, format='PNG', optimize=True)
    return b.getvalue()


def build(chipped, meadow, wood, stone, existing, check):
    assert not any(p.startswith((f'assets/{NS}/', f'data/{NS}/')) for p in existing), 'candidate namespace is already in use'
    glassblower = read(chipped, 'data/chipped/recipe/glassblower.json')
    groups = [e['tag'].split(':')[1] for e in glassblower['ingredients']]
    ids, tags = {}, {}
    templates = {}
    for group in groups:
        ids[group], tags[group] = family(chipped, group)
        for identifier in ids[group]:
            templates[identifier] = describe(chipped, identifier)
    # Canonicalize RGB by first occurrence while retaining every position and alpha.
    # This distinguishes a mere RGB swap from an extra pattern in another dye.
    def signature(path):
        ranks = {}
        im = image(chipped, texture(path))
        return im.size, tuple((ranks.setdefault(p[:3], len(ranks)), p[3]) for p in pixels(im))

    def face(desc):
        return desc['models'][desc['active_block_models'][0]]['textures']['all']

    def white_matches(path, reference):
        src, dst = (image(chipped, texture(p)) for p in (reference, path))
        mapping = {}
        return src.size == dst.size and all(
            a[3] == b[3] and (a[3] != 255 or a == b)
            and mapping.setdefault(a[:3], b[:3]) == b[:3]
            for a, b in zip(pixels(src), pixels(dst), strict=True)
        )

    dye_equivalences = {}
    for group in groups:
        if 'stained_glass' not in group or group.endswith('_pane'):
            continue
        for identifier in ids[group]:
            ref = identifier.replace(group, 'yellow_stained_glass')
            left, right = templates[identifier], templates[ref]
            assert left['athena_loader'] == right['athena_loader']
            assert left['ctm_textures'].keys() == right['ctm_textures'].keys()
            white = group == 'white_stained_glass'
            pairs = [(face(left), face(right)), *((a, right['ctm_textures'][k])
                     for k, a in left['ctm_textures'].items())]
            for a, b in pairs:
                assert (white_matches(a, b) if white else signature(a) == signature(b)), (identifier, a)
            dye_equivalences[identifier] = ref

    uncolored = {key: ids[key] for key in ('glass', 'glass_pane')}
    source_texture_ids = {face(templates[x]) for key in groups if not key.endswith('_pane') for x in ids[key]}
    source_texture_ids.update(t for d in templates.values() for t in d['ctm_textures'].values())
    # Track pixel duplicates against the relevant original Chipped and Meadow inputs.
    source_pixels = {image(chipped, texture(t)).tobytes() for t in source_texture_ids}
    source_pixels.update(image(meadow, p).tobytes() for p in meadow.namelist()
                         if '/textures/block/' in p and 'glass_window' in p and p.endswith('.png'))
    # Verify the clear family has no translucent glass tint even in its CTM tiles.
    for identifier in uncolored['glass']:
        desc = templates[identifier]
        for t in set(desc['ctm_textures'].values()) | {face(desc)}:
            assert set(alpha(image(chipped, texture(t)))) <= {0, 255}

    results, bases, files, textures, content_seen, rows = [], {}, set(), set(), {}, []
    for material, dye in (('artisan', 'yellow'), ('ornate', 'red')):
        base = f'{material}_glass_window'
        target = image(meadow, texture(f'meadow:block/{base}_pane'))
        end = image(meadow, texture(END))
        group = f'{dye}_stained_glass'
        family_refs = {
            tid for identifier in ids[group]
            for tid in (face(templates[identifier]), *templates[identifier]['ctm_textures'].values())
        }
        lut = palette([image(chipped, texture(tid)) for tid in sorted(family_refs)], target, material)
        for is_pane in (False, True):
            suffix = '_pane' if is_pane else ''
            base_id = f'meadow:{base}{suffix}'
            jf = f'data/meadow/recipe/{base}{suffix}.json'
            desc = describe(meadow, base_id, meadow.namelist() if is_pane else None)
            desc['recipe'] = {'path': jf, **read(meadow, jf)}
            desc['glassblower_group'] = None
            desc['direct_meadow_jar_block_or_item_tags'] = [
                p for p in meadow.namelist() if '/tags/' in p and p.endswith('.json')
                and ('/tags/block/' in p or '/tags/item/' in p)
                and base_id in read(meadow, p).get('values', [])
            ]
            desc['texture_stats'] = {}
            for obj in desc['models'].values():
                for tid in sorted(set(obj.get('textures', {}).values())):
                    if tid.startswith('meadow:'):
                        im = image(meadow, texture(tid))
                        desc['texture_stats'][texture(tid)] = {'size': im.size, 'alpha_histogram': alpha(im)}
            if is_pane:
                multiparts = read(meadow, desc['blockstate'])['multipart']
                desc['connected_multipart'] = multiparts
                assert {p['when']['part'] for p in multiparts} == {0, 1, 2, 3}
                assert len(desc['active_block_models']) == 20
            bases[base_id] = desc
            for identifier in ids[group+suffix]:
                pattern = identifier.split(':')[1].split(f'_{group}')[0]
                output = f'{NS}:{pattern}_{base}{suffix}'
                template = templates[identifier]
                mode = template['athena_loader']
                row = {'source_block_id': base_id, 'chipped_template_block_id': identifier,
                       'candidate_output_id': output, 'template_tags': tags[group+suffix],
                       'template_workbench': 'chipped:glassblower', 'output_recipe_group': None,
                       'proposed_isolated_group': f'{NS}:{base}{suffix}'}
                results.append(row)
                ns, name = output.split(':')
                block_model = f'{ns}:block/{name}'
                required = (state(output), model(block_model), model(f'{ns}:item/{name}'),
                            f'data/{ns}/loot_table/blocks/{name}.json')
                assert not set(required) & existing, f'existing resource at candidate ID: {output}'
                if is_pane:
                    row.update(status='blocked', reason='Meadow part=0..3 uses distinct connected face roles and a separate edge and custom inventory; Chipped standard pane or Athena pane roles do not match. Needs a separate behavior/model design.', output_textures=[])
                    continue
                if mode == 'athena:limited_pillar':
                    row.update(status='blocked', reason='Athena limited_pillar uses material slot 0 (particle) for the vertical cap. It cannot keep the opaque Meadow end while retaining the Chipped particle/base face without a separate loader/model adaptation.', output_textures=[])
                    continue
                assert mode in (None, 'athena:ctm')
                base_face = face(template)
                roles = {'side/particle/item': base_face}
                roles.update({key: val for key, val in template['ctm_textures'].items() if key != 'particle'})
                if mode:
                    assert template['ctm_textures']['particle'] == base_face
                refs = {k: image(chipped, texture(tid)) for k, tid in roles.items()}
                row.update(status='prepared_ctm' if mode else 'prepared_static',
                           reason=('Directional Athena CTM side roles, with opaque Meadow up/down cap retained; client validation required.' if mode else
                                   'Static full cube; Chipped side motif, original Meadow cube-column shape and opaque up/down cap.'),
                           rgb_map={''.join(f'{v:02x}' for v in p): ''.join(f'{v:02x}' for v in q) for p, q in sorted(lut.items())},
                           reused_textures={'up/down': texture(END)}, output_textures=[])
                dest_roles, out_images = {}, {}
                for role, src in refs.items():
                    out = recolor(src, lut)
                    tid = block_model if role == 'side/particle/item' else f'{ns}:block/ctm/{name}/{role}'
                    path = texture(tid)
                    assert path not in existing and path not in files, path
                    if out.tobytes() in content_seen:
                        # Some original Athena roles are already pixel-identical. Reuse
                        # only within the same variant and for an identical source tile.
                        previous_path, previous_source, previous_id = content_seen[out.tobytes()]
                        assert previous_id == output and previous_source == src.tobytes(), (path, previous_path)
                        path = previous_path
                        tid = path.removesuffix('.png').removeprefix(f'assets/{ns}/textures/')
                        tid = f'{ns}:{tid}'
                    else:
                        assert out.tobytes() not in source_pixels, path
                        emit(path, png(out), check)
                        files.add(path)
                        textures.add(path)
                        content_seen[out.tobytes()] = (path, src.tobytes(), output)
                    with Image.open(HERE/path) as saved:
                        verify_pixels(src, saved.convert('RGBA'), lut)
                    dest_roles[role], out_images[role] = tid, out
                    row['output_textures'].append({'role': role, 'chipped_path': texture(roles[role]),
                                                    'path': path, 'alpha_histogram': alpha(src)})
                bs = {'variants': {'': {'model': block_model}}}
                side = dest_roles['side/particle/item']
                if mode:
                    ctm = {k: dest_roles[k] for k in template['ctm_textures'] if k != 'particle'}
                    ctm['particle'] = side
                    bs |= {'athena:loader': mode, 'ctm_textures': {'default': ctm, 'up': END, 'down': END}}
                row['output_model_files'] = list(required[:3])
                row['required_client_render_layer'] = 'translucent'
                for path, obj in zip(required[:3], [bs,
                    {'parent': 'minecraft:block/cube_column', 'textures': {'side': side, 'particle': side, 'end': END}},
                    {'parent': block_model}], strict=True):
                    assert path not in files
                    emit(path, (json.dumps(obj, indent=2)+'\n').encode(), check)
                    files.add(path)
                if pattern in ('circular', 'ornate'):
                    role = 'side/particle/item' if not mode else 'vertical'
                    rows.append(Row(f'{material.title()} cube / {pattern}\n'+('CTM vertical tile' if mode else 'Static side'),
                                    [target, refs[role], out_images[role], end]))
        rows.append(Row(f'{material.title()} pane / blocked\nMeadow part=3 has its own face', [target,
                        image(chipped, texture(f'chipped:block/{group}/circular_{group}')), None,
                        image(meadow, texture(f'meadow:block/{base}_pane_top'))]))
    assert len({r['candidate_output_id'] for r in results}) == len(results)
    assert files == {p.relative_to(HERE).as_posix() for p in (HERE/'assets').rglob('*') if p.is_file()}
    for path in files - textures:
        j = json.loads((HERE/path).read_text())
        for ref in models_in(j):
            assert model(ref) in files, ref
        parent = j.get('parent')
        if parent and parent.startswith(f'{NS}:'):
            assert model(parent) in files, parent
        ctm = j.get('ctm_textures', {})
        refs = [*j.get('textures', {}).values(), *ctm.get('default', {}).values()]
        refs.extend(ctm[k] for k in ('up', 'down') if k in ctm)
        assert all(texture(t) in files or texture(t) in existing for t in refs), path
    emit('comparison.png', png(chart(rows)), check)
    wood_masks = [p for p in wood.namelist() if '/ch/glass/' in p and p.endswith('_m.png')]
    stone_class = 'net/mehvahdjukaar/stone_zone/modules/chipped/ChippedModule.class'
    assert len(wood_masks) == 11 and stone_class in stone.namelist()
    return {'totals': {**dict(Counter(r['status'] for r in results)), 'base_blocks': len(bases),
                       'candidates': len(results), 'generated_png_files': len(textures),
                       'generated_model_files_including_blockstates': len(files-textures),
                       'clear_pattern_rejections': 2*sum(map(len, uncolored.values())),
                       'verified_exact_existing_coverage': 0},
            'meadow_bases': bases, 'candidates': results,
            'chipped_templates': {x: templates[x] for x in sorted(set(uncolored['glass']+uncolored['glass_pane']) | {r['chipped_template_block_id'] for r in results})},
            'chipped_glassblower_recipe': {'path': 'data/chipped/recipe/glassblower.json', **glassblower},
            'clear_templates_excluded': {'reason': 'Only alpha 0/255 in clear face and CTM tiles; Meadow glazing is translucent and palette-only cannot change alpha.',
                                         'groups': uncolored, 'tag_files': {group: tags[group] for group in uncolored}},
            'stained_dye_index': {'reason': 'Same coordinate and alpha layout across dye siblings, including CTM roles. White sometimes collapses a pair of glass tones; the opaque frame is unchanged and white adds no pattern. One motif set per material; yellow/red follow Meadow crafting ingredients.',
                                 'cube_templates_by_group': {g: ids[g] for g in groups if 'stained_glass' in g and not g.endswith('_pane')},
                                 'pane_templates_by_group': {g: ids[g] for g in groups if 'stained_glass' in g and g.endswith('_pane')},
                                 'cube_texture_equivalence_to_yellow': dye_equivalences},
            'coverage': {'wood_good': {'static': 'WoodType-only Chipped glass module; no exact Meadow material selection.',
                                        'verified_mask_paths': sorted(wood_masks), 'other_framed_glass_mask': 'assets/everycomp/textures/block/pw/tiger_framed_glass_m.png',
                                        'runtime_exact_candidates': 'not verified'},
                         'stone_zone': {'static': 'StoneType Chipped module; no window glass entry set.', 'class': stone_class, 'runtime_exact_candidates': 'not verified'},
                         'snapshot_probe': {'source': 'read-only Every Compat snapshot, run/probe.log',
                                            'observed': 'COMPAT-RESULT glassblower meadow:artisan_glass_window count=0 reversible=true',
                                            'other_meadow_inputs': 'not probed', 'candidate_registration': 'none'}}}


if __name__ == '__main__':
    main()
