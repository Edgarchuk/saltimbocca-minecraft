# BloomingNature cactus × Chipped

Asset-only audit for Saltimbocca Minecraft 1.21.1 Fabric. Inputs are the SHA-512-verified lock entries for BloomingNature 1.1.15, Chipped 4.0.2, Every Compat (Wood Good) 2.11.66, Stone Zone 2.11.23 and Athena 4.0.6. The generator checks candidate resource paths and namespace against all 153 locked mod JARs.

| Confirmed BloomingNature block | Chipped patterns | PNGs | Coverage before expansion |
| --- | ---: | ---: | --- |
| `bloomingnature:cactus_planks` | 48 | 88 | 0 workbench alternatives |
| `bloomingnature:cactus_door` | 20 | 60 | 0 workbench alternatives |
| `bloomingnature:cactus_trapdoor` | 23 | 23 | 0 workbench alternatives |
| `bloomingnature:cactus_window` | blocked | 0 | 0 workbench alternatives |
| **Generated** | **91** | **171** | |

Completeness is the union of Chipped block/item family tags over all 11 donor woods, cross-checked against the corresponding blockstate index. Same-named patterns from different woods are one candidate, not separate colourways. The preferred sources are oak for planks/doors and birch for trapdoors; patterns they lack use the first listed species alphabetically. This retains the mangrove-exclusive planks patterns and bamboo-specific patterns, not just the 38-plank Wood Good control set.

- **Planks:** Includes all 10 Athena CTM patterns: `center`, `empty`, `horizontal`, `vertical`, and `particle`/fallback. The remaining variants include every weighted model face and inventory reference.
- **Doors and trapdoors:** Every original door model set has 32 state entries, 8 block models and 3 textures (upper, lower and inventory). Each trapdoor has 16 state entries, 3 block models (open, top, bottom) and 1 shared texture; inventory references the bottom model. The manifest records exact source model and slot paths, hashes, family tags and workbench recipe. Template state rotations, model UVs and render behavior would need to remain intact when integrating.
- **Window blocker:** `cactus_window` has four vertical `part` states, each with a set of multipart pane models, plus a shared edge and an inventory model. Chipped plain glass panes are the nearest family, but neither their normal multipart models nor their Athena `pane_ctm` loaders supply equivalent vertical-part glazing roles. The manifest records both model graphs; no fabricated panes. Ten other `cactus_*` blocks (button, fence, gate, pressure plate, slab, stairs and the four sign forms) have no matching Chipped family. BloomingNature's cactus plants and boats are not variants of the wood blocks.

## Evidence and verification

[`runtime-coverage.txt`](runtime-coverage.txt) is from a local, isolated copy of the Fabric server snapshot with the lock-matched server-side JARs. [`CactusCoverageProbe.java`](CactusCoverageProbe.java) confirms the four bases exist and checks **all matching** Chipped workbench recipes, not only the first match. It found no cactus IDs in Chipped, Every Compat or Stone Zone and no IDs in the candidate namespace. Positive controls returned 38/20/23 aspen plank/door/trapdoor alternatives and 63 slate alternatives. The ten unmatched siblings were not runtime-probed. No generated block was registered or client-render-tested.

[`manifest.json`](manifest.json) indexes the 91 candidates and their PNGs under [`generated/assets/`](generated/assets/). [`comparison.png`](comparison.png) shows base, selected original Chipped texture and result. Only exact visible RGB swatches from the BloomingNature material are applied; role-appropriate ramps can merge nearby Chipped shades, and decorative accents are recoloured too. Every saved PNG was reopened and checked pixel by pixel against the source at the same coordinate using the published position-independent LUT, with exact dimensions and alpha. All 171 paths are distinct and match the manifest. Four groups have identical individual PNG pixels (listed in the manifest); they are kept under their separate source role paths, and no two full variant texture sets are identical.

## Reproduce

Python 3.14.3 and Pillow 12.3.0 were used. Supply one or more read-only directories with the exact lock-named JAR files (e.g. the Every Compat snapshot and client JAR caches):

```sh
python3 -m pip install Pillow==12.3.0
python3 research/chipped-remaining/cactus/generate.py \
  --mods "$(head -1 /tmp/salt-everycompat-test-dir)/run/mods" \
  --mods /path/to/remaining/locked/client/mods
```

The generator writes only the cactus research deliverables. This is not an installable mod or resource pack: proposed IDs, workbench groups and tags are indexed, not registered. Nothing in the active pack or `pack/chipped-brick-wool` was changed.
