# Hearth & Timber roofing × Chipped

Research assets only for Saltimbocca 0.1.17-pilot, Minecraft 1.21.1 Fabric. No registration, recipes, active-pack changes or deployment.

| Hearth & Timber roof group | Existing families / block IDs | Complete candidate triples | Unique PNGs |
| --- | ---: | ---: | ---: |
| Wood shingles | 24 / 72 | 96 | 96 |
| Terracotta shingles | 1 / 3 | 9 | 9 |
| Patchwork shingles | 1 / 3 | 2 | 2 |
| Thatch (four stages, plus four waxed counterparts) | 8 / 24 | 56 | 48 |
| **Total** | **34 / 102** | **163** | **155** |

A triple contains a full block, slab and stairs (489 candidate IDs in total). Wood uses all four audited wooden piece patterns (shavings, brick bond, bricky and tiled); vanilla roof woods use their exact native Chipped counterparts when present, other woods use the oak pattern with their own H&T roof palette. Terracotta uses four masonry tile silhouettes and five native ceramic layouts. Patchwork uses two Chipped light/dark checkered layouts with the exact mixed H&T palette; it does not assert a native Chipped mixed-material roof. Thatch uses both the vertical hay-block side and cut-end PNGs, keeps H&T orientation and weathering/wax classes, and shares artwork for waxed counterparts. One hay motif (`rich`) collapses to `pale` in both roles at every target stage (eight family-pattern pairs omitted); eight other individual role collisions are shared, not copied.

**Incompatible:** Five connected terracotta candidates (15 shape IDs) are indexed but emit no PNGs. The original Athena loader uses `empty`, `center`, `horizontal`, `vertical` and `particle`, whereas the native roof blocks use regular cube/slab/stair models with no connection slots. The manifest preserves every source role and path; copying only the fallback texture would silently discard the connected pattern. Pillars, parquet, single blank tiles and other rejected candidates are listed separately with examples and exact source models.

**Missing:** No native Chipped roof set or true matching slab/stair references. The Chipped `tiny_layered_*_slabs` are `cube_all` design names, not slabs. No native Chipped mixed wood/ceramic patchwork roof or weathering/wax roof chain. These omissions are distinct from incompatible references. The nine static ceramic and two checkered alternatives, and both hay roles, do not require new geometry or CTM.

**Existing coverage:** All 26 shingle families already have their full/slab/stair colorways in Hearth & Timber 1.0.7; no base colorway is proposed again. Pale oak is registered by `ObjectRegistry` but crafting the source full block is gated on `vanillabackport`, absent from this lock. Other compat wood recipes retain their original `hearth_and_timber:compat_enabled` condition. Chipped 4.0.2's shipped tags have no H&T roof IDs. Wood Good 2.11.66 `ChippedMainModule` keys its patterns to `planks`; Stone Zone 2.11.23 `ChippedModule` takes `StoneType` geology entries, including scales and tiles, not H&T roof shapes. The modules named `MacawRoofsModule` are not Hearth & Timber integrations. These are static findings, not a roof runtime test. The pre-existing `probe.log` verifies raw aspen and pine planks (38 reversible outputs each), raw cactus planks (zero), and some geology (for example 63 reversible Slate variants), not roofing IDs, new recipes or client rendering. Exact roof runtime coverage is **unverified**. Source tags, recipes, Chipped reference workbench recipe paths, blockstate rotations, models and PNG roles are in `manifest.json`.

## Files and verification

- `manifest.json`: deterministic family, source block and template indexes, candidate IDs, statuses, texture bindings, RGB lookup tables, and hashes. `source_blocks` contains the original full, slab and 40-orientation stair selectors and model definitions. Follow `application_contract` to bind variant textures without changing shape/rotation/UV behavior.
- `assets/saltimbocca_chipped_roofs/textures/block/`: 155 unique 16×16 RGBA PNGs at Minecraft JAR-relative paths. No client blockstate or runtime registration files are shipped; candidate IDs are proposals only.
- `comparison.png`: target roof, original Chipped reference and generated result; includes a blocked CTM example.

From the repo root, with Python 3.11+ and **Pillow 12.3.0** installed:

```sh
python3 research/chipped-remaining/shingles/generate.py
python3 research/chipped-remaining/shingles/generate.py --verify
# Optional: append --snapshot /path/to/read-only/run to both commands.
```

The default uses `/tmp/salt-everycompat-test-dir` (read-only pointer to the server snapshot), resolves exact filenames from `pack/lock.json`, and verifies SHA-512 for all four source/coverage JARs before opening them. Keep the same snapshot, including its optional `probe.log`, when verifying the recorded evidence. For manual static evidence: `javap -c -p` the Wood Good `net.mehvahdjukaar.every_compat.modules.chipped.ChippedMainModule`, Stone Zone `net.mehvahdjukaar.stone_zone.modules.chipped.ChippedModule`, and H&T `net.satisfy.hearth_and_timber.core.registry.ObjectRegistry` from those four locked inputs.

The generator checks palette membership and the exact lookup at every original pixel coordinate, original dimensions and full alpha plane, role bindings against all referenced native models, uniqueness against generated and native RGBA images, and exact paths by reopening an in-memory ZIP. Palette rank compression may merge colors (not positions); no interpolation, drawing, translation, rotation or resampling touches packaged textures. Static namespace checks cover the 119 available lock-listed JARs and local pack resources; client-only locked JARs not present in the server snapshot and dynamic registries were not scanned. The approved blue-brick and tweed-wool assets were not touched.
