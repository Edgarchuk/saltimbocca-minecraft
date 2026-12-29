# Saltimbocca Chipped expansion — wool and fabrics

Research assets for Minecraft 1.21.1 Fabric; nothing is installed or published. See [comparison.png](comparison.png) for original patterns, material swatches and results, [manifest.json](manifest.json) for every candidate and blocker, and [generated/assets/](generated/assets/) for the staged client resources.

| Scope | Materials | New candidates | New PNGs |
|---|---:|---:|---:|
| Meadow chambray, jacquard, plaid, rustic, tweed and warped wool | 6 | 119 | 185 |
| Meadow linen, Alpine Whispers homespun wool, Dusty Decorations burlap block | 3 | 60 | 93 |
| **Total** | **9** | **179** | **278** |

Chipped 4.0.2 ships the same 20 wool pattern names in all 16 dye groups. The white variants supply the original pixels, model layout and state structure. All 20 are accounted for per material: 180 IDs including the existing `saltimbocca_chipped_materials:knitted_tweed_wool`. It remains byte-for-byte unchanged at its existing path (PNG SHA-256 `02006e05be47195e49a0f7e8a44c87b945b41ec54d25effd9d4936a202613f34`). The other approved block, `offset_blue_bricks`, and the existing add-on JAR were not changed.

**Connected wool:** Cornered, Crafted and Harsh Quilted (27 candidates) retain Athena's `athena:ctm` loader and exact `center`, `empty`, `horizontal`, `vertical`, and `particle` references, including the common empty tile shared by Cornered and Crafted. All roles are covered; original Chipped fallback/item models are preserved with texture IDs rewritten. Rectangle's unreferenced 32×32 `_ctm` PNG is not used. The nine duplicate-image pairs are intentional: Chipped's Cornered fallback and center images are pixel-identical and retained at separate role paths. No accidental pixel duplicates were found.

**Blocked:** 15 related sources, including 220 explicit source/template pairs. Meadow's seven carpets and Alpine Whispers' homespun carpet have fringe geometry and a separate fringe texture; Dusty Decorations' burlap carpet adds separate side/underside trim. Chipped's carpet and carpet CTM models do not supply those roles. Brewery patterned wool and carpet have a separate, dynamically tinted overlay with no Chipped counterpart. Burlap awning, sack, slab and stairs have no Loom template of the same shape. Furniture, beds, decorative awnings, hide rugs and moss carpets are not exact fabric-cube/Loom matches. `manifest.json` lists the actual model and texture roles for the blocked carpet and layered pairs; no substitute tile or shaped model was made.

**Coverage evidence:** All 153 locked JARs were found and SHA-512 checked, including Meadow 1.4.13, Chipped 4.0.2, Athena 4.0.6, Wood Good 2.11.66 and Stone Zone 2.11.23. Shipped workbench recipes and their item-tag memberships have no upstream match for these target IDs. The prior compatibility snapshot's `run/probe.log` directly shows `loom_table meadow:tweed_wool count=0` before the pilot; it also records Wood Good's Chipped modules using wood/leaves types and Stone Zone's using stone types. The separate materials snapshot passed `MaterialProbe`, including both directions of the approved tweed recipe. No other target received a direct runtime probe. No new candidate registration, recipe lookup, or connected client render was run.

**Integration boundary:** `generated/` is a staging root with 537 blockstate/block-model/item-model JSONs and the 278 PNGs, not a runnable mod. The manifest records isolated `chipped:workbench` groups and proposed block/item wool tags; burlap is an exact full-cube fabric match but is not tagged as wool. When integrating, extend the existing tweed item tag rather than replacing its recipe, and add registration, loot, tags and runtime checks separately. The paths and model/texture references were checked against the staging layout, all locked JARs and the packaged pilot; dynamic registry collisions were not tested.

## Reproduce or verify

Python 3.11+ with Pillow 12.3.0; tested with Python 3.14.3. Supply directories with original locked filenames. The command reads snapshots without changing them, and writes or verifies files only here. For byte verification use the same Pillow build (PNG compression or preview font rasterization can vary across builds).

```sh
python3 -m pip install Pillow==12.3.0
E=$(tr -d '\n' < /tmp/salt-everycompat-test-dir)
P="$HOME/Library/Application Support/PrismLauncher/instances"
python3 research/chipped-remaining/wool/generate.py --check \
  --jar-dir "$E/run/mods" \
  --jar-dir "$P/saltimbocca-everycompat-test/minecraft/mods" \
  --jar-dir "$P/saltimbocca-compat-check/minecraft/mods" \
  --jar-dir "$P/1.21.1/minecraft/mods"
```

Omit `--check` to regenerate. Each new RGB map is independent of position and preserves distinct Chipped RGB values. The palette uses the target swatches and, only when needed, interpolation between them to preserve every source shade. Connected tiles share one map per material so seams retain consistent colors. The generator decodes each output and verifies its original dimensions, exact same-coordinate alpha, and expected RGB at every coordinate. There is no rotation, scaling, mirroring, or texture overlay in the generated PNGs; only the comparison uses nearest-neighbor enlargement.
