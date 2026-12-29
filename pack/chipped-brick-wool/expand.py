"""Assemble the audited Chipped asset families and their isolated workbench groups."""

from collections import defaultdict
from itertools import chain
import json
from pathlib import Path
import sys
from typing import NamedTuple
import zipfile

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parents[1] / 'research' / 'chipped-remaining'
NAMESPACE = 'saltimbocca_chipped_materials'


class Variant(NamedTuple):
    block_id: str
    base_id: str
    group_id: str
    material: str
    assets: dict[str, bytes]
    state: str
    tool_tags: tuple[str, ...] = ()
    roof_shape: str = ''
    thatch_links: tuple[str, ...] = ()


def manifest(family):
    return json.loads((RESEARCH / family / 'manifest.json').read_bytes())


def assets(root, paths):
    return {path: (root / path).read_bytes() for path in paths}


def variants():
    for entry in manifest('brick')['candidates']:
        if entry['status'] != 'generated':
            continue
        state = entry['packaged_paths']['blockstate']
        yield Variant(entry['candidate_output_id'], entry['source_block_id'],
                      entry['candidate_item_tag_and_recipe_group'], 'brick',
                      assets(RESEARCH / 'brick/resources', (*entry['packaged_paths'].values(),
                             *(t['candidate'] for t in entry['textures'].values()))), state, ('mineable/pickaxe',))
    for entry in manifest('wool')['variants']:
        if entry['status'] != 'generated_assets':
            continue
        state = entry['output_blockstate']
        yield Variant(entry['candidate_output_id'], entry['source_block_id'], entry['loom_group'],
                      'wool' if entry['proposed_tags'] else 'burlap',
                      assets(RESEARCH / 'wool/generated', (state, entry['output_block_model'], entry['output_item_model'],
                             *(t['path'] for t in entry['textures_by_role'].values()))), state)
    for entry in manifest('reclaimed-pine')['candidates']:
        if entry['status'] != 'generated_assets':
            continue
        base = entry['source_block_id']
        kind = 'trapdoor' if base.endswith('_trapdoor') else 'door' if base.endswith('_door') else 'wood'
        state = entry['output_blockstate']
        yield Variant(entry['candidate_output_id'], base, entry['proposed_separate_group_tag'], kind,
                      assets(RESEARCH / 'reclaimed-pine/generated', (state, *(m['output'] for m in entry['models']),
                             *(t['output'] for t in entry['textures']))), state, ('mineable/axe',))
    for entry in manifest('hearth-stone')['variants']:
        if entry['status'] != 'generated':
            continue
        state = next(path for path in entry['assets'] if '/blockstates/' in path)
        yield Variant(entry['candidate'], entry['source'], entry['recipe_group'], 'stone',
                      assets(RESEARCH / 'hearth-stone/generated', (*entry['assets'],
                             *(t['output'] for t in entry['textures'].values()))), state, ('mineable/pickaxe',))
    with zipfile.ZipFile(RESEARCH / 'coverage/generated-assets.zip') as archive:
        for entry in manifest('coverage')['records']:
            if entry['status'] != 'generated_assets':
                continue
            base = entry['source_block']
            group = entry['candidate_item_tag'].removeprefix('#')
            station = entry['workbench'].split(':', 1)[1]
            kind = {'mason_table': 'stone', 'glassblower': 'pane' if base.endswith('_pane') else 'glass',
                    'alchemy_bench': 'metal', 'botanist_workbench': 'earth', 'carpenters_table': 'wood'}[station]
            if base.endswith(':ancient_sand'):
                kind = 'sand'
            if base.endswith(('_hay_block', '_ball')):
                kind = 'hay'
            if base.endswith('_moss'):
                kind = 'moss'
            tags = tuple(p.split('/tags/block/', 1)[1].removesuffix('.json')
                         for p in entry['source_direct_tags_in_owner_jar']
                         if p.startswith('data/minecraft/tags/block/') and ('/mineable/' in p or '/needs_' in p))
            for candidate in entry['variants']:
                if candidate['status'] != 'generated_assets':
                    continue
                state = candidate['blockstate']
                paths = (state, *candidate['models'], *(t['path'] for t in candidate['textures']))
                yield Variant(candidate['candidate_output'], base, group, kind,
                              {path: archive.read(path) for path in paths}, state, tags)
    for entry in manifest('windows')['candidates']:
        if entry['status'] not in ('prepared_static', 'prepared_ctm'):
            continue
        state = next(path for path in entry['output_model_files'] if '/blockstates/' in path)
        yield Variant(entry['candidate_output_id'], entry['source_block_id'], entry['proposed_isolated_group'], 'glass',
                      assets(RESEARCH / 'windows', (*entry['output_model_files'],
                             *(t['path'] for t in entry['output_textures']))), state)


def roof_variants():
    roofs = manifest('shingles')
    stages = ('thatch', 'weathered_thatch', 'drying_thatch', 'aged_thatch')
    ready = {(r['family'], r['motif']): r for r in roofs['candidates']
             if r['status'] in ('generated', 'shares_unwaxed_textures')}
    for (family, motif), row in sorted(ready.items()):
        textures = row['texture_bindings']
        for shape, block_id in row['candidate_output_ids'].items():
            base = row['source_block_ids'][shape]
            source = roofs['source_blocks'][base]
            ns, name = block_id.split(':', 1)
            grouped = {path.removeprefix('assets/hearth_and_timber/models/').removesuffix('.json'): model
                       for path, model in source['models'].items()}
            references = {f'hearth_and_timber:{old}': f'{ns}:block/{name}/{old.split("/", 1)[1]}'
                          for old in grouped}
            state = id_path(block_id, 'blockstates')
            output = assets(RESEARCH / 'shingles', textures.values())
            blockstate = source['blockstate']
            output[state] = encode(json.loads(_rewrite_model_refs(blockstate, references)))
            output[id_path(block_id, 'models/item')] = encode({'parent': references[source['item_model']['parent']]})
            for old, model in grouped.items():
                target = references[f'hearth_and_timber:{old}']
                bindings = {slot: texture_id(textures['all'] if 'all' in textures else
                                            textures['end' if slot in ('end', 'top', 'bottom') else 'side'])
                            for slot in model['textures']}
                output[id_path(target, 'models')] = encode({**model, 'textures': bindings})
            unwaxed = family.removeprefix('waxed_')
            links = ()
            if unwaxed in stages:
                stage = stages.index(unwaxed)
                def get(target):
                    return ready[(target, motif)]['candidate_output_ids'][shape]
                links = (get(stages[stage + 1]) if stage < 3 and family == unwaxed else '-',
                         get(stages[stage - 1]) if stage > 0 and family == unwaxed else '-',
                         get('waxed_' + unwaxed) if family == unwaxed else '-', get(stages[0]))
            kind = 'thatch' if links else 'wood' if any('mineable/axe' in t for t in source['tags']['block']) else 'stone'
            tools = tuple(t.removeprefix('#minecraft:') for t in source['tags']['block'] if ':mineable/' in t)
            if not tools:
                tools = ('mineable/pickaxe',)
            yield Variant(block_id, base, f'{ns}:{base.split(":", 1)[1]}', kind, output, state, tools, shape, links)


def _rewrite_model_refs(value, references):
    encoded = json.dumps(value)
    for old, new in references.items():
        encoded = encoded.replace(json.dumps(old), json.dumps(new))
    return encoded


def id_path(identifier, folder):
    ns, name = identifier.split(':', 1)
    return f'assets/{ns}/{folder}/{name}.json'


def texture_id(path):
    _, ns, relative = path.removesuffix('.png').split('/', 2)
    return f'{ns}:{relative.removeprefix("textures/")}'


def cactus_variants(chipped):
    for entry in manifest('cactus')['variants']:
        if entry['status'] != 'generated_assets_only':
            continue
        block_id = entry['candidate_output_id']
        base = entry['source_block_id']
        donor_id = entry['chipped_template_block_id']
        kind = 'trapdoor' if base.endswith('_trapdoor') else 'door' if base.endswith('_door') else 'wood'
        model_manifest = entry['template_models']
        old_names = (*model_manifest['models'], model_manifest['item_model'])
        ns, name = block_id.split(':', 1)
        donor = donor_id.split(':', 1)[1]
        renamed = {old: old.replace('assets/chipped/', f'assets/{ns}/').replace(donor, name) for old in old_names}
        if len(set(renamed.values())) != len(renamed):
            raise ValueError(f'Non-unique model output paths for {block_id}')
        references = {old.removeprefix('assets/').replace('/models/', ':', 1).removesuffix('.json'):
                      new.removeprefix('assets/').replace('/models/', ':', 1).removesuffix('.json')
                      for old, new in renamed.items()}
        references.update({texture_id(t['template_png']): texture_id(t['output_png']) for t in entry['textures']})

        def translate(value):
            if isinstance(value, str):
                return references.get(value, value)
            if isinstance(value, list):
                return [translate(item) for item in value]
            if isinstance(value, dict):
                return {k: translate(v) for k, v in value.items()}
            return value

        state = id_path(block_id, 'blockstates')
        output = assets(RESEARCH / 'cactus/generated', (t['output_png'] for t in entry['textures']))
        for old, new in {**renamed, model_manifest['blockstate']: state}.items():
            output[new] = encode(translate(json.loads(chipped.read(old))))
        yield Variant(block_id, base, entry['candidate_family_tag'], kind, output, state, ('mineable/axe',))


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n').encode()


def block_shape(row):
    state = json.loads(row.assets[row.state])
    keys = set(state.get('variants', {}))
    if row.material == 'pane' and ('multipart' in state or state.get('athena:loader', '').startswith('athena:pane')):
        return 'pane'
    fields = {assignment.split('=')[0] for key in keys if key for assignment in key.split(',')}
    if row.material == 'door' and fields == {'facing', 'half', 'hinge', 'open'}:
        return 'door'
    if row.material == 'trapdoor' and fields == {'facing', 'half', 'open'}:
        return 'trapdoor'
    if row.roof_shape == 'slab' and keys == {'type=top', 'type=bottom', 'type=double'}:
        return 'slab'
    if row.roof_shape == 'stairs' and fields == {'facing', 'half', 'shape'}:
        return 'stairs'
    if keys == {'axis=x', 'axis=y', 'axis=z'}:
        return 'axis'
    if keys == {''}:
        return row.material if row.material in ('glass', 'sand') else 'cube'
    raise ValueError(f'Unsupported blockstate shape for {row.block_id}: {sorted(keys)}')


def cached_cactus():
    with zipfile.ZipFile(HERE / 'cactus-models.zip') as models:
        for entry in manifest('cactus')['variants']:
            if entry['status'] != 'generated_assets_only':
                continue
            block_id = entry['candidate_output_id']
            base = entry['source_block_id']
            kind = 'trapdoor' if base.endswith('_trapdoor') else 'door' if base.endswith('_door') else 'wood'
            state = id_path(block_id, 'blockstates')
            ns, name = block_id.split(':', 1)
            donor = entry['chipped_template_block_id'].split(':', 1)[1]
            originals = (*entry['template_models']['models'], entry['template_models']['item_model'])
            paths = (state, *(p.replace('assets/chipped/', f'assets/{ns}/').replace(donor, name) for p in originals))
            data = {path: models.read(path) for path in paths}
            data.update(assets(RESEARCH / 'cactus/generated', (t['output_png'] for t in entry['textures'])))
            yield Variant(block_id, base, entry['candidate_family_tag'], kind, data, state, ('mineable/axe',))


def resources():
    output: dict[str, bytes] = {}

    def put(path, data):
        if path in output and output[path] != data:
            raise ValueError(f'Conflicting content at {path}')
        output[path] = data

    groups: dict[str, set[str]] = defaultdict(set)
    lineage = {}
    names: dict[str, dict[str, str]] = defaultdict(dict)
    known_names = HERE / f'resources/assets/{NAMESPACE}/lang/en_us.json'
    names[NAMESPACE].update(json.loads(known_names.read_bytes()))
    loot_path = f'data/{NAMESPACE}/loot_table/blocks/offset_blue_bricks.json'
    template = json.loads((HERE / 'resources' / loot_path).read_bytes())
    tags = defaultdict(list)
    rows = []
    links = []
    seen = set()
    for row in chain(variants(), cached_cactus(), roof_variants()):
        ns, name = row.block_id.split(':', 1)
        if row.block_id in seen:
            raise ValueError(f'Duplicate ID: {row.block_id}')
        seen.add(row.block_id)
        shape = block_shape(row)
        for path, data in row.assets.items():
            put(path, data)
        if lineage.setdefault(row.group_id, row.base_id) != row.base_id:
            raise ValueError(f'Multiple bases for {row.group_id}')
        groups[row.group_id].update((row.base_id, row.block_id))
        rows.append(f'{row.block_id}\t{row.base_id}\t{row.material}\t{shape}')
        if row.thatch_links:
            links.append('\t'.join((row.block_id, *row.thatch_links)))
        names[ns][f'block.{ns}.{name}'] = name.replace('_', ' ').title()
        loot = json.loads(json.dumps(template).replace(f'{NAMESPACE}:offset_blue_bricks', row.block_id))
        if shape == 'door':
            loot['pools'][0]['conditions'].append({'condition': 'minecraft:block_state_property',
                                                 'block': row.block_id, 'properties': {'half': 'lower'}})
        if shape == 'slab':
            loot['pools'][0]['entries'][0]['functions'] = [
                {'function': 'minecraft:set_count', 'count': 2, 'conditions': [
                    {'condition': 'minecraft:block_state_property', 'block': row.block_id,
                     'properties': {'type': 'double'}}]}, {'function': 'minecraft:explosion_decay'}]
            loot['pools'][0].pop('conditions')
        put(f'data/{ns}/loot_table/blocks/{name}.json', encode(loot))
        for tag in row.tool_tags:
            tags['block/' + tag].append(row.block_id)
        for vanilla_tag in {'wool': ('wool',), 'door': ('wooden_doors',),
                            'trapdoor': ('wooden_trapdoors',)}.get(row.material, ()):
            for registry in ('block', 'item'):
                tags[f'{registry}/{vanilla_tag}'].append(row.block_id)
    for group, ids in groups.items():
        ns, name = group.split(':', 1)
        tag = f'data/{ns}/tags/item/{name}.json'
        old = HERE / 'resources' / tag
        if old.exists():
            ids.update(json.loads(old.read_bytes())['values'])
        put(tag, encode({'values': sorted(ids)}))
        recipe = f'data/{ns}/recipe/{name}.json'
        if not (HERE / 'resources' / recipe).exists():
            put(recipe, encode({'type': 'chipped:workbench', 'ingredients': [{'tag': group}]}))
    for tag, ids in tags.items():
        path = f'data/minecraft/tags/{tag}.json'
        old = HERE / 'resources' / path
        existing = json.loads(old.read_bytes())['values'] if old.exists() else []
        put(path, encode({'values': sorted(set(existing) | set(ids))}))
    for ns, entries in names.items():
        put(f'assets/{ns}/lang/en_us.json', encode(entries))
    put('saltimbocca-materials.tsv', ('\n'.join(sorted(rows)) + '\n').encode())
    put('saltimbocca-workbenches.txt', ('\n'.join(sorted(groups)) + '\n').encode())
    put('saltimbocca-thatch.tsv', ('\n'.join(sorted(links)) + '\n').encode())
    return output


if __name__ == '__main__':
    output = Path(sys.argv[1])
    if len(sys.argv) == 3:
        # Refresh template-derived JSON only from the version-locked Chipped donor JAR.
        with zipfile.ZipFile(sys.argv[2]) as chipped, zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as target:
            for row in cactus_variants(chipped):
                for path, data in sorted(row.assets.items()):
                    if path.endswith('.json'):
                        entry = zipfile.ZipInfo(path, (1980, 1, 1, 0, 0, 0))
                        target.writestr(entry, data, zipfile.ZIP_DEFLATED)
        sys.exit(0)
    for path, data in resources().items():
        dest = output / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
