"""Summarize measured recipe/registry results and classify intentionally ungenerated bases."""
from dataclasses import asdict
import re


def add_coverage(results, candidates, bases, registry, recipes, jar_for, layout, describe):
    seen = set(candidates)

    def add(block, status, reason, **extra):
        if block in seen:
            return
        seen.add(block)
        jar = jar_for.get(block)
        results.append(dict(source_block=block, status=status, reason=reason,
                            runtime_base=('registered with item' if bases.get(block) else 'not tested or no item'),
                            source_assets=describe(layout(jar, block, item=False)) if jar else None, **extra))

    for block, matches in sorted(recipes.items()):
        if not matches or block.startswith('minecraft:'):
            continue
        add(block, 'already_covered', 'Loaded workbench already returns these exact registered IDs and reverses to the base.'
            if all(r.reversible for r in matches) else 'Loaded workbench has variants; reversibility is incomplete.',
            existing_recipes=[asdict(r) for r in matches])

    for ns, names in {'bloomingnature': 'aspen baobab chestnut cypress ebony fan_palm fir larch swamp_cypress swamp_oak',
                      'meadow': 'pine', 'alpinewhispers': 'arolla_pine'}.items():
        for tree in names.split():
            for i, vanilla in enumerate(('minecraft:glass', 'minecraft:glass_pane')):
                pane = bool(i)
                window = f'{ns}:{tree}_window' + ('_pane' if pane else '')
                group = [r for r in recipes[vanilla] if r.id == 'chipped:glassblower'][0]
                prefix = f'everycomp:ch/{ns}/'
                options = [out for out in group.results if out.startswith(prefix)
                           and (out.rsplit('/', 1)[1].startswith(tree+'_') or tree+'_' in out.rsplit('/', 1)[1])
                           and out.endswith('_glass_pane' if pane else '_glass')]
                # Avoid substring matches between Cypress and Swamp Cypress, for example.
                all_trees = names.split()
                options = [out for out in options if not any(other != tree and other.endswith('_' + tree)
                           and other + '_' in out.rsplit('/', 1)[1] for other in all_trees)]
                assert len(options) == 11 and all(registry[out] for out in options), (window, options)
                records = dict(source_block=vanilla, palette_wood=f'{ns}:{tree}_planks', status='already_covered_framed_glass',
                               reason='Wood Good framed variants are already accessible from vanilla glass/glass pane; do not make competing equivalents.',
                               workbench=group.id, reversible=group.reversible, existing_outputs=options)
                results.append(records)
                if window in bases:
                    assert not recipes[window]
                    add(window, 'blocked', 'Wood Good covers this wood color from vanilla glass, not this window ID. The existing window uses a distinct shape/state or palette separation; do not replace it with generic framed glass.',
                        nearest_reference_tag='#chipped:glass_pane' if pane or ns == 'bloomingnature' else '#chipped:glass',
                        related_existing_outputs=options, client_compatibility='not tested')
    for block in sorted(bases):
        ns, key = block.split(':')
        if block in seen or ns == 'minecraft:':
            continue
        if ns == 'bloomingnature' and key.startswith('cactus_') or ns == 'meadow' and key.startswith('reclaimed_pine_'):
            owner = 'cactus' if key.startswith('cactus_') else 'reclaimed-pine'
        elif ns == 'meadow' and re.fullmatch(r'(artisan|ornate)_glass_window(_pane)?', key):
            owner = 'windows'
        elif ns == 'lilis_pottery' and key.endswith('_bricks'):
            owner = 'brick'
        elif ns == 'meadow' and (key.endswith('_wool') or key == 'linen') or block in {'alpinewhispers:homespun_wool','brewery:patterned_wool','dustydecorations:burlap_block'}:
            owner = 'wool'
        elif ns == 'hearth_and_timber' and ('splitstone' in key or 'rubblestone' in key):
            owner = 'hearth-stone'
        else:
            owner = None
        if owner:
            add(block, 'sibling_scope', 'This worker did not generate variants for another worker’s family.', owner=owner)
        elif ns in {'bloomingnature','meadow','alpinewhispers'} and re.fullmatch(r'(stripped_)?(?:aspen|baobab|chestnut|cypress|ebony|fan_palm|fir|larch|swamp_cypress|swamp_oak|pine|arolla_pine)_wood', key):
            add(block, 'no_matching_stock_family', 'All-bark wood is not a log-end variant. Chipped 4.0.2 has no corresponding all-bark workbench family.')
        elif block == 'bloomingnature:floating_leaves':
            add(block, 'blocked', 'Tinted double-sided horizontal plane; actual Chipped leaf models are cutout cubes/columns, not the floating plane.', nearest_reference_tag='#chipped:oak_leaves')
        elif block == 'supplementaries:flax_block':
            add(block, 'blocked', 'Independent upper and lower textures in a six-face cube; Chipped hay uses a single shared end role. No direct end-role match.', nearest_reference_tag='#chipped:hay_block')
        elif block == 'yungscavebiomes:ancient_sandstone':
            add(block, 'same_material_not_generated', 'Raw separate top/bottom/side roles do not match cube-all Sandstone patterns; one group is proposed from the already-registered smooth same-material base.', related_base='yungscavebiomes:smooth_ancient_sandstone')
        elif block == 'dustydecorations:smooth_seastone':
            add(block, 'same_material_not_generated', 'Do not add a competing root for already-covered seastone.', related_base='dustydecorations:seastone')
        else:
            add(block, 'not_selected', 'Registry/workbench lookup completed; no asset-family claim. Optional derivative, special behavior, or not selected in this bounded pass.')
    for ns, key in [('yungscavebiomes','marble'), ('yungscavebiomes','travertine')]:
        block = f'{ns}:{key}'
        assert block not in bases and block in jar_for
        add(block, 'not_registered', 'Exact JAR contains the model/blockstate, but the ID is absent from the booted block registry; do not create an asset family for static leftovers.')
