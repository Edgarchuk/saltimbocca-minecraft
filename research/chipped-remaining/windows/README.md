# Meadow artisan and ornate windows — Chipped 4.0.2 audit

This is a research asset set for Saltimbocca 1.21.1 Fabric, not a mod or a resource-pack override. It changes no existing ID and registers no blocks, render layers, tags, recipes, or loot tables.

| Meadow source | Static cube drafts | Athena CTM cube drafts | Blocked |
|---|---:|---:|---:|
| Artisan glass window | 5 | 5 | 1 pillar |
| Ornate glass window | 5 | 5 | 1 pillar |
| Artisan glass window pane | 0 | 0 | 11 panes |
| Ornate glass window pane | 0 | 0 | 11 panes |
| **Total** | **10** | **10** | **24** |

**60 recolored PNGs** and **60 draft JSON assets** (20 blockstates plus block and item models). The [manifest](manifest.json) records IDs, statuses, exact template and output paths, ordered pane multipart conditions, texture roles, palette maps, and recipe/tag evidence. [Comparison](comparison.png) shows composited texture samples, not in-game renders.

## What fits

- **Static cubes:** circular, large diamond, square, vertical stripe (Chipped spells the ID `vertical_stiped`), and woven. Meadow registers the windows as full `Block`s and models them as `cube_column`: its translucent face supplies side and particle, with `meadow:block/ornate_glass_window_top` as the opaque up/down texture on **both** windows. Chipped's static stained-glass templates are full `cube_all` blocks; only their original face PNG is recolored, and Meadow's `cube_column` and original opaque cap stay in the drafts. These are not panes or drop-in Chipped `cube_all` models.
- **Connected cubes:** fancy, ornate, raster, small, and tiled. All original roles are present: base/item/particle plus Athena `empty` (0), `vertical` (1), `horizontal` (2), and `center` (3). Locked Athena `ConnectedBlockModel$Factory.parseMaterials` accepts a `default` CTM map and directional texture strings. The draft assigns the recolored CTM map to lateral faces and the unchanged Meadow texture to `up`/`down`. This is a directional model adaptation, not a claim that existing Meadow cubes connect. Client-test culling, atlas loading, blending, and state/neighbor behavior before accepting it.
- **Transparency and frame:** clear Chipped glass has only alpha 0/255 on face and CTM tiles, unlike the tinted Meadow glazing. The 21 clear designs per shape yield 84 exclusions across the four bases; no clear/wood-framed substitutions. Stained Chipped has translucent glass (102/163) and an opaque frame (255), while the Meadow main face uses 163/255. The drafts keep Chipped's exact alpha, so transmission and frame coverage are **not identical to Meadow**. They borrow Meadow face colors, not its original frame silhouette. Separate glass and frame RGB ramps use actual swatches from each Meadow main face. The map is fixed per material, independent of position and texture role.
- **Dye selection:** Meadow crafts artisan from yellow stained glass and ornate from red stained glass (both with pine planks). Across all 16 Chipped dyes, comparison of corresponding face/CTM PNGs confirms the same pixel layout and alpha. White sometimes merges two glass RGB tones without changing the opaque frame; it does not add a distinct pattern. Yellow/red each supply the full applicable motif set, rather than repeating each motif for every dye. Existing Meadow recipes and Chipped `glassblower` tag sets are indexed; no conversions are shipped. Proposed groups are isolated per Meadow material and shape, not the vanilla stained groups.

## Blockers and existing coverage

- **Panes:** Meadow uses Foundation `WindowBlock` (pane geometry, four horizontal connections, waterlogging and vertical `part`). It selects `0` main, `1` bottom, `2` mid, or `3` top on same-block vertical adjacency. Each part has five active model roles (`post`, `side`, `side_alt`, `noside`, `noside_alt`), plus the block has a separate edge PNG and a custom inventory model. The additional `middle_*` models are packaged but not active. Ordinary Chipped stained panes point to a single `pane` face plus vanilla `glass_pane_top`; Athena panes instead use `pane_ctm` or `pane_pillar` and their own texture-role sets. Sharing a face PNG with a cube doesn't provide Meadow's vertical variants, framed edge, or inventory. No approximate pane PNGs/models emitted.
- **Arched cube pillar:** Chipped declares Athena `limited_pillar`: `particle`, `self` (0), `top` (1), `center` (2), `bottom` (3). Athena's `CAP` quad uses material slot 0, also the particle sprite. It cannot retain the opaque Meadow cap independently of the original Chipped face/particle under that schema. Separate loader/model work required; no partial tile set emitted.
- **Wood Good and Stone Zone:** No exact material coverage verified. Wood Good 2.11.66 `ChippedGlassModule` declares 11 cube and 11 pane `WoodType` sets from Chipped oak-framed templates, using planks and frame masks (e.g. `block/ch/glass/circle_oak_glass_m.png`); they recolor wood, not Meadow's artisan/ornate stained material. The separately packaged `pw/tiger_framed_glass_m.png` mask is not a Meadow block/recipe and does not count. Stone Zone 2.11.23 `modules.chipped.ChippedModule` declares `StoneType` entries (masonry, stone pillars, etc.), not these windows. The read-only snapshot `run/probe.log` reports 506 WoodType blocks from Chipped Glass and 448 StoneType blocks from Chipped, but shows **0** Glassblower outputs for `meadow:artisan_glass_window`. The other three Meadow inputs and dynamic registry collisions were not probed. No client validation or runtime coverage is claimed for these drafts.

## Reproduce / verify

Python 3.11+ with Pillow 12.3.0 (PNG serialization and comparison chart font may vary with other builds). Pass read-only directories with the exact lock filenames. The original run used 119 JARs from the Every Compat server snapshot and the remaining 34 from the local compat-check client snapshot:

```sh
server="$(head -1 /tmp/salt-everycompat-test-dir)/run/mods"
client="$HOME/Library/Application Support/PrismLauncher/instances/saltimbocca-compat-check/minecraft/mods"
python3 research/chipped-remaining/windows/generate.py "$server" "$client"
python3 research/chipped-remaining/windows/generate.py --check "$server" "$client"
```

The generator verifies SHA-512 for all 153 locked mod JARs, including Meadow 1.4.13, Foundation 1.1.3 and Athena 4.0.6. It checks candidate namespace/asset collisions against those JARs and the approved local brick/wool resources, validates packaged asset references, rejects extra files and accidental duplicate RGBA payloads, and reopens every PNG to verify size, byte-for-byte alpha, and the RGB lookup at each original coordinate. No rotation, scaling, masking, or pixel relocation is used in generated textures; only the comparison chart is scaled for display.
