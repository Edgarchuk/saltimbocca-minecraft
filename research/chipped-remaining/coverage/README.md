# Chipped residual coverage — Saltimbocca 1.21.1 Fabric

**Artifacts:** [manifest.json](manifest.json), [generated-assets.zip](generated-assets.zip), [comparison.png](comparison.png), [runtime.log](runtime.log), [verified-jars.tsv](verified-jars.tsv). Research only: the ZIP contains `assets/` entries, not a mod, resource-pack overlay, or add-on update. Candidate IDs use the unused `saltimbocca_chipped_coverage` namespace.

## What the locked pack already covers

The existing [Every Compat probe](../../../dist/research/everycompat-chipped-probe.log) was the baseline. A new Java 21 probe booted a disposable copy with all **119** server-side JARs SHA-512 matched to `pack/lock.json`, including Chipped **4.0.2**, Wood Good **2.11.66**, and Stone Zone **2.11.23**. It called every loaded `chipped:workbench` recipe that matched each queried item and checked each output's reverse result. The log lists exact registry and recipe IDs.

| Verified existing coverage | Evidence |
|---|---|
| Wood Good: 76 reversible input groups | The ten fully registered BloomingNature wood types, Meadow pine, and AlpineWhispers arolla pine each return 38 plank, 11 log, 16 stripped-log, 20 door and 23 trapdoor outputs. All 16 tested compatible foliage inputs return 11 each, **including Meadow yellow pine and alpine birch leaves**. Coverage verifies conversions, not the alpine birch hanging state or Better Leaves client rendering. |
| Stone Zone: 7 reversible input groups | BloomingNature cragstone 62, laterit/marlstone/slate/travertin 63 each, Meadow limestone 62, Dusty Decorations seastone 65. This evidence does not extend to independently registered cobbled or mossy blocks. |
| Wood Good framed glass: 24 wood/form pairs, 264 outputs | 11 full blocks and 11 panes per wood for 10 BloomingNature woods, Meadow pine and arolla pine. Each is registered and present in the reversible `chipped:glassblower` results for **vanilla** glass or glass pane. The existing wood window IDs themselves return no variants; e.g. BloomingNature aspen uses a 36-entry `part`-aware pane state, unlike the vanilla pane template. Meadow pine has a separate cube end texture and a multipart pane. No generic replacements were generated for those windows. |
| Approved local add-on: 2 reversible input groups | `offset_blue_bricks` and `knitted_tweed_wool` both land in their original single-output groups. Neither block, asset, source nor mod JAR was edited. |

## Residual assets

**60** registered bases without a matching runtime workbench recipe; **2,178** packaged candidate IDs, **4,152** distinct per-material PNG paths, **10,921** archive entries. **568** candidates use original Athena state loaders; their exact CTM/pillar/giant socket references, including pane and edge roles, are listed and packaged. Two candidate sand variants were omitted as exact model/state/pixel duplicates after mapping; see `duplicate_not_packaged` in the manifest.

The main wood residual is **`meadow:alpine_birch_log`**, not its leaves: 11 patterns with separate end and bark textures and the original axis models. The other sets cover 17 cobbled/mossy masonry bases, 2 moss cubes, 5 dyed clays, gneiss, 3 hay-like bales, 6 metal storage blocks, smooth ancient sandstone, ancient sand, 2 soils, ash bricks, and all 10 Dusty Decorations seaglass colors in both block and pane form. Newly spotted matches include wet hay, refined steel/silver, raw silver, and seaglass. Seaglass candidates intentionally preserve **Chipped's** alpha, so they are more transparent than the source material. Moss overlays use separate moss/stone RGB ramps; color and readability still need visual review.

## Exclusions and validation limits

- **16 blocked** in this worker's audit: 14 original wood window forms, BloomingNature floating leaves (flat tinted plane versus Chipped foliage cube), and Supplementaries flax (distinct top and bottom; Chipped hay has one shared end). Exact source model and texture roles are in the manifest. **24** all-bark wood/stripped-wood bases have no matching stock Chipped family; an end-grain log is not a substitute.
- Static `yungscavebiomes:marble` and `:travertine` models are not registered in the audited runtime. Use one root per material: smooth ancient sandstone is the proposed cube root, not raw ancient sandstone; smooth seastone is not a second root. `not_selected` records are explicitly not asset coverage (optional derivatives, raw ores, unstable/special forms, etc.). `sibling_scope` hands off cactus, reclaimed pine, Meadow artisan/ornate panes/windows, fabrics, Lili’s baked brick and Hearth & Timber stone. Shingles are a sibling pass, not probed here.
- Palette mapping reads each original PNG in place, changes RGB through a deterministic position-independent lookup per material/role, and retains exact dimensions and alpha at every index. Transparent hidden RGB is retained. The ZIP was checked for unique entries and IDs, valid model, parent and texture references, CRC integrity and conflicts with existing registry/static block IDs. Re-running on the same inputs produced identical asset ZIP, manifest and comparison hashes.
- **Not tested:** candidate registration, workbench/loot integration and group isolation, drop/axis/falling behavior, client rendering, biome tint, Better Leaves, blend/culling, and Athena connectivity in-world. The comparison is texture art, not a gameplay screenshot. The exact runtime query is [probe-filter.txt](probe-filter.txt); anything outside it was not exhaustively audited. Only the server-side lock set plus the vanilla client JAR was used; no deployed server or installed client was modified.

## Reproduce

Python 3.11+ with Pillow 12.3.0; rebuilding runtime evidence also requires Java/JDK 21, Bash, Perl and a bootstrapped copy of the exact 1.21.1 Fabric server. The renderer reads the official vanilla 1.21.1 client JAR (SHA-1 pinned in the script) for the pane edge and stock model references. Paths are read-only inputs.

```bash
cd research/chipped-remaining/coverage
RUN=/path/to/bootstrapped/server/run
CLIENT=/path/to/minecraft-1.21.1-client.jar
JAVA_HOME=/path/to/jdk21 bash probe.sh "$RUN"   # optional: refresh runtime.log and verified-jars.tsv
PYTHONDONTWRITEBYTECODE=1 python3 generate.py "$RUN" "$CLIENT"
```
