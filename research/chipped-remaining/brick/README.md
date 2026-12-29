# Lili’s Pottery × Chipped bricks — Minecraft 1.21.1 Fabric

This is an isolated art and model deliverable, not an installed add-on. [Manifest](manifest.json) indexes every block, texture role, ID and pack-relative path. [Comparison](comparison.png) shows Pottery bases, Chipped originals and the corresponding results. [Resources](resources/) is the candidate resource root; nothing here is wired into the active pack.

## Coverage

| Pottery family | Templates | New variants | Retained | New PNGs |
|---|---:|---:|---:|---:|
| Handmade | 130 | 130 | 0 | 243 |
| Black | 130 | 130 | 0 | 243 |
| Blue | 130 | 129 | 1 | 242 |
| Red | 130 | 130 | 0 | 243 |
| White | 130 | 130 | 0 | 243 |
| Yellow | 130 | 130 | 0 | 243 |
| **Total** | **780** | **779** | **1** | **1,457** |

- **Template scope:** the two Chipped 4.0.2 Mason workbench groups `#chipped:bricks` and `#chipped:borderless_bricks` each have 65 Chipped blocks and the same base `minecraft:bricks`. The vanilla base is not an output. Mud, Nether, red Nether and mossy stone bricks have different vanilla bases and are not palette variants of this family. Pottery slabs, stairs, walls and its separate chiseled blocks are not palette bases.
- **Special models:** per family, 22 Athena CTM, 8 Athena connected pillar and 2 Athena 2×2 giant models. These have all original texture roles, including shared CTM tiles, pillar cap/end and particle, giant quadrants, and block/item fallback. The other 98 templates are `cube_all`, including 6 pillar-named and 2 slab-named templates that are full cubes in Chipped. The manifest flags these names separately. No art role or model is blocked; 2,337 JSON files accompany the PNGs.
- **Approved items:** `saltimbocca_chipped_materials:offset_blue_bricks` and `saltimbocca_chipped_materials:knitted_tweed_wool` are never staged in `resources/`. Their active resource bytes match the existing packwiz JAR; the manifest records both PNG hashes. The approved blue offset independently passes the current Chipped offset dimensions/alpha and position-independent RGB-map check.
- **Recipe proposal:** one isolated `chipped:workbench` item-tag group per Pottery base, including that base and its generated variants. Keep the existing `saltimbocca_chipped_materials:blue_bricks` group and approved offset ID. The manifest lists the proposed memberships; no recipe or tag changes are staged.

## Existing coverage and runtime limits

The exact lock-pinned JARs were read, not modified: Chipped 4.0.2, Lili’s Pottery 1.0.3, Every Compat (Wood Good) 1.21-2.11.66, Stone Zone 1.21-2.11.23 and Athena 4.0.6. SHA-512 matched `pack/lock.json` for those five inputs and all 119 lock-named JARs present in the server snapshot. Client-only JARs not in that snapshot were not scanned.

- None of the six Pottery base IDs is in the audited Chipped tags. The two compat JARs have no packaged `ch/lilis_pottery` blockstates. Wood Good's Chipped modules cover wood/logs, doors, glass and leaves, not masonry. Stone Zone has a dynamic Chipped module based on `StoneType` and andesite templates. Its ordinary `*_bricks` detector in `StoneTypeRegistry.detectTypeFromBlock` delegates to `RockType.newSubBlockType` and requires a companion block for the captured type. The tested type names and their `_block`/`block_` forms are absent from Pottery's blockstates. This evidence does not rule out runtime-only integrations.
- The archived Every Compat runtime probe reports **zero** Mason results for `lilis_pottery:blue_bricks` *before* the approved offset add-on; that probe did not test the other five bricks. Their runtime coverage is **unverified**, not zero. Candidate registration, workbench pagination and Athena client rendering were **not** run. Those checks are required before integration; there was no game deployment.

## Regenerate and verify

From the repository root, using Python 3.10+ and Pillow 12.3.0:

```sh
python -m pip install Pillow==12.3.0
python research/chipped-remaining/brick/generate.py
# Or explicitly supply a directory of original lock-named JARs:
python research/chipped-remaining/brick/generate.py --mods /path/to/mods --compat-log /path/to/archived/probe.log
```

The default reads `run/mods` and `run/probe.log` through `/tmp/salt-everycompat-test-dir`. The explicit log is optional; without one the manifest marks historical runtime coverage as unverified. The approved asset check reads the current source resources and local packwiz add-on JAR. The generator only writes within this directory; use a fresh candidate `resources/` directory if updating a lock or changing the output paths. Do not run with `python -O`, as it disables the verification assertions.

The RGB lookup is shared across every texture and role of a material, including both template groups. It uses clay and grout ramps from the actual Pottery palettes (all three handmade model faces contribute). When a target ramp has fewer swatches, it interpolates adjacent sampled RGBs rather than collapsing Chipped shades and losing pattern detail. Every saved PNG can be inverted through its LUT to recover the exact original RGBA bytes at each pixel index, with the original 16×16 or 32×32 dimensions. No source pixels move or change alpha. Chipped's blockstate options and model parents are retained; only asset references change.

Verification found **no new ID collisions or accidental pixel duplicates**. There are 132 inherited identical-PNG groups (22 per family), including 36 pairs of blocks with equivalent render inputs (6 per family). These correspond to distinct original Chipped IDs or intentional roles; all are listed in the manifest. The existing blue offset is the only expected ID match. The generated tree contains no stale or extraneous files.
