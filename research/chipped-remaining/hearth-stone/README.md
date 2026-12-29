# Hearth & Timber stone / Chipped 4.0.2

| Hearth full block | Exact Chipped Mason ingredient tag | New variants |
|---|---|---:|
| `splitstone` | `#chipped:stone` | 62 |
| `mossy_splitstone` | `#chipped:mossy_cobblestone` | 66 |
| `groutless_rubblestone` | `#chipped:cobblestone` | 66 |
| `pointed_rubblestone` | `#chipped:cobblestone` | 66 |
| `plastered_rubblestone` | `#chipped:cobblestone` | 66 |
| `covered_rubblestone` | `#chipped:smooth_stone` | 66 |
| **Total** | | **392** |

Hearth registers no bare `rubblestone` or `mossy_rubblestone`: there are four rubble grades and two splitstone treatments. The six full blocks have distinct source palettes: gray, gray with moss, exposed rubble, pointed mortar, broader plaster, and pale lime cover. Each gets the complete Chipped variant list from its selected Mason tag, excluding the vanilla input. The plastered input's original model references `plastered_rubbletone.png` (spelling in the JAR).

**Installed coverage:** `runtime.txt` is an isolated Minecraft 1.21.1 / Fabric 0.20.1 dedicated-server probe of the exact lock JARs, including Chipped 4.0.2, Hearth 1.0.7, Wood Good 2.11.66 and Stone Zone 2.11.23. All 24 Hearth source IDs were registered as blocks and items. None matched any loaded `chipped:workbench` recipe; neither compat namespace registered a splitstone or rubblestone item/block. As a positive control, `bloomingnature:slate` matched `stonezone:ch/mason_table`, with 63 distinct results, all reversible. The installed Brick & Wool sample IDs were present and were not altered.

**Assets:** `generated/assets/` contains 710 unique PNGs (738 material/reference sprite pairs before sharing identical PNGs), 392 blockstates, and 784 block/item models. The 96 connected variants include 66 Athena CTM, 24 Athena pillars and six 2×2 giant patterns. The original slot assignments, model/parent geometry, dimension metadata, and fallback/item model roles are retained; all role sprites are recolored, including the shared CTM tiles and pillar caps. The same RGB lookup applies at every coordinate across a material's entire family, including CTM. It maps brightness ranks to actual Hearth swatches and retains the exact five common moss greens. PNG dimensions and alpha are unchanged; no pixels are moved. `comparison.png` is a nearest-neighbor swatch comparison, not a game render.

**Blocked:** 18 native shaped inputs (six slabs, six stairs, four walls and two paths) have no matching Chipped template geometry in the selected tag families. Chipped's `tiny_layered_*_slabs` are full cubes. The manifest records the native blockstates, models, parent and texture slots without generating substitute shapes. The 392 candidate IDs and six isolated reversible recipe groups are proposals; this artifact does not register blocks, install recipe tags, or run the candidate models in a client.

## Reproduce

Requires Python 3.10+ and Pillow 12.3.0; the optional installed-case probe also needs JDK 21, Bash, Perl, and a bootstrapped server snapshot. Run from repository root:

```sh
H=research/chipped-remaining/hearth-stone
RUN="$(head -n 1 /tmp/salt-everycompat-test-dir)/run"
# Optional: reproduce runtime evidence in a disposable copy. Set JAVA_HOME to JDK 21.
bash "$H/probe.sh" "$RUN" > "$H/runtime.txt"
python3 "$H/generate.py" "$RUN/mods"
```

The generator hashes all 119 server-side lock JARs and checks candidate block/item IDs against the probe and JAR asset paths (including the approved addon). It reopens every output PNG to check the coordinatewise LUT and exact alpha, rejects duplicate block render definitions or native-cube matches, then round-trips the asset tree through a ZIP to check root-relative paths, CRCs, model/texture references, and unique decoded PNGs. `manifest.json` indexes all inputs, source tags/recipes, candidates, model roles, destination paths and counts.
