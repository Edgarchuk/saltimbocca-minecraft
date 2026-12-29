# Meadow reclaimed pine × Chipped 4.0.2

Research assets only for the Saltimbocca Minecraft 1.21.1 Fabric lock. [Manifest](manifest.json) indexes every source block, Chipped template ID, alternate template IDs for the same pattern slot, candidate ID, tag, model, and PNG role. [Comparison](comparison.png) shows representative base / original Chipped / recolored sprites. [Asset ZIP](assets.zip) contains the same files as `generated/` at their exact `assets/saltimbocca_chipped_reclaimed_pine/` paths. It is not a mod JAR or a standalone resource pack.

## Coverage

| Meadow source | Chipped pattern slots | Output |
| --- | ---: | --- |
| `reclaimed_pine_planks` | 48 | All slots, including the mangrove- and bamboo-only patterns and all Athena tiles. |
| `reclaimed_pine_door` | 20 | All slots, each with lower, upper and inventory textures; original 32 states and eight block models. |
| `reclaimed_pine_trapdoor` | 23 | All slots, each using its one texture across the original 16 states, three block models and inherited item model. |
| `reclaimed_pine_slab`, `reclaimed_pine_stairs` | 0 | Blocked: registered by Meadow, but Chipped has no matching wooden shape or Carpenter group. Its `tiny_layered_*_slabs` are `cube_all` blocks, not slabs. |

**Total: 91 candidates, 171 PNGs, 459 model/blockstate JSONs.** The 10 connected plank blocks include all 40 Athena connection tiles and their standalone/particle textures. Only those five Meadow blocks are registered; there is no reclaimed pine log or wood.

The slot inventory takes the union of Chipped's Carpenter item tags across all eleven vanilla woods, cross-checked against the corresponding blockstates. Common planks use birch templates; mangrove and bamboo provide the remaining plank slots. `natural` uses spruce to avoid conflating the birch fallback texture with mangrove's `ringed` after recoloring. Doors use oak; trapdoors use oak except `classic`, which uses spruce. This is one candidate per pattern slot, not one candidate per colorway.

The [stock server probe](runtime-evidence.txt) found zero Carpenter outputs beyond the input for every reclaimed block and no other registered reclaimed-pine block/item IDs. The probe ran with the locked server JARs, including Chipped, Wood Good, and Stone Zone. This is not a result for the generated assets: the proposed blocks and separate reclaimed Carpenter groups are not registered or wired into recipes here. In-client rendering, render-layer choice and placement/behaviour of the proposed blocks have not been tested. Nothing was deployed.

## Palette and verification

- Every PNG starts with the exact selected Chipped PNG. One RGB lookup per block applies across its block, item and CTM roles. No transform, resampling, overlay or pixel-position-dependent recoloring is applied to output textures. Image dimensions, alpha bytes, and RGB of fully transparent pixels stay exact.
- Visible wood shades map by luma rank to the corresponding Meadow source's warm wood colors. When there are more template shades than palette anchors, intermediate RGBs are interpolated between adjacent Meadow anchors so distinct original shades do not collapse. Wood Good's matching binary oak masks identify hardware, glass, foliage and similar protected colors; the masks are classification evidence only, not composited. Any RGB used in both regions stays unchanged everywhere, with those colors listed explicitly in the manifest.
- `generate.py --check` re-verifies inputs against `pack/lock.json`, reverses each palette map and checks equality at every source pixel, resolves generated model/texture references, checks exact packaged ZIP paths and file content, and checks for ID conflicts and complete duplicate variants. No ID collisions, complete duplicate variants, or newly introduced raster duplicates were found. The manifest lists the two pairs of identical rasters already present in the templates, retained at their distinct role paths.

## Reproduce

Python 3.11+ and Pillow 12.3.0. Point the generator at the read-only, lock-named server `mods/` directory; it checks SHA-512 for all lock inputs present and requires every locked server file. From the repository root:

```sh
JARS="$(head -n 1 /tmp/salt-everycompat-test-dir)/run/mods"
python3 research/chipped-remaining/reclaimed-pine/generate.py --jars "$JARS"
python3 research/chipped-remaining/reclaimed-pine/generate.py --jars "$JARS" --check
```

[ReclaimedProbe.java](ReclaimedProbe.java) is the independent server-side audit. To rerun it, copy the Fabric 1.21.1 test server to a disposable directory (no existing world required), keep all lock-verified server mods and no local add-ons, and compile with JDK 21 against the Fabric intermediary server JAR, Fabric Loader, remapped Fabric API base/lifecycle events, Brigadier, DataFixerUpper, and Chipped. Package the compiled class as a Fabric mod with `environment: server` and `entrypoints.server: ["ReclaimedProbe"]`; run Java 21 with server binding `127.0.0.1`, port `0`. It prints `RECLAIMED` lines at `SERVER_STARTED` and stops the server. Do not write to the input snapshots.
