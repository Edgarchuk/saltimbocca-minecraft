package saltimbocca.chipped_materials;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.function.Supplier;
import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.registry.FlammableBlockRegistry;
import net.satisfy.hearth_and_timber.core.block.WeatheringThatchBlock;
import net.satisfy.hearth_and_timber.core.block.WeatheringThatchSlab;
import net.satisfy.hearth_and_timber.core.block.WeatheringThatchStairs;
import net.minecraft.class_1747;
import net.minecraft.class_1767;
import net.minecraft.class_1792;
import net.minecraft.class_2248;
import net.minecraft.class_2323;
import net.minecraft.class_2378;
import net.minecraft.class_2380;
import net.minecraft.class_2465;
import net.minecraft.class_2482;
import net.minecraft.class_2504;
import net.minecraft.class_2506;
import net.minecraft.class_2510;
import net.minecraft.class_2680;
import net.minecraft.class_2533;
import net.minecraft.class_2960;
import net.minecraft.class_4970.class_2251;
import net.minecraft.class_7923;
import net.minecraft.class_8177;
import net.minecraft.class_8805;
import net.minecraft.class_8812;

public final class MaterialAddon implements ModInitializer {
    private static final String MOD_ID = "saltimbocca_chipped_materials";
    private static final List<class_2248> TRANSLUCENT = new ArrayList<>();
    private static final List<class_2248> CUTOUT = new ArrayList<>();
    private static final Map<class_2960, Thatch> THATCH = new HashMap<>();

    public record Thatch(String next, String previous, String waxed, String fresh) { }

    public static Thatch thatch(class_2248 block) {
        return THATCH.get(class_7923.field_41175.method_10221(block));
    }

    public static class_2248 thatchTarget(String target) {
        if (target.equals("-")) return null;
        var id = class_2960.method_60654(target);
        var registry = class_7923.field_41175;
        if (!registry.method_10250(id)) throw new IllegalStateException("Unknown roof transition: " + target);
        return registry.method_10223(id);
    }

    private static BufferedReader resource(String path) {
        var input = Objects.requireNonNull(MaterialAddon.class.getResourceAsStream(path), path);
        return new BufferedReader(new InputStreamReader(input, StandardCharsets.UTF_8));
    }

    @Override public void onInitialize() {
        register(MOD_ID + ":offset_blue_bricks", "minecraft:bricks", "brick", "cube");
        register(MOD_ID + ":knitted_tweed_wool", "minecraft:white_wool", "wool", "cube");
        try (var rows = resource("/saltimbocca-thatch.tsv")) {
            for (String row; (row = rows.readLine()) != null;) {
                var fields = row.split("\t", -1);
                if (fields.length != 5) throw new IllegalArgumentException("Invalid thatch row: " + row);
                var id = class_2960.method_60654(fields[0]);
                if (THATCH.putIfAbsent(id, new Thatch(fields[1], fields[2], fields[3], fields[4])) != null) {
                    throw new IllegalArgumentException("Duplicate thatch row: " + row);
                }
            }
        } catch (IOException e) {
            throw new IllegalStateException("Cannot load thatch transitions", e);
        }
        try (var rows = resource("/saltimbocca-materials.tsv")) {
            for (String row; (row = rows.readLine()) != null;) {
                var fields = row.split("\t", -1);
                if (fields.length != 4) throw new IllegalArgumentException("Invalid Chipped material row: " + row);
                register(fields[0], fields[1], fields[2], fields[3]);
            }
        } catch (IOException e) {
            throw new IllegalStateException("Cannot load Chipped materials", e);
        }
    }

    static List<class_2248> translucent() { return List.copyOf(TRANSLUCENT); }
    static List<class_2248> cutout() { return List.copyOf(CUTOUT); }

    // Fabric intermediary names for Minecraft 1.21.1.
    private static void register(String name, String source, String material, String shape) {
        var id = class_2960.method_60654(name);
        var registry = class_7923.field_41175;
        var baseId = class_2960.method_60654(source);
        var fallback = switch (material) {
            case "brick" -> "bricks";
            case "wool", "burlap" -> "white_wool";
            case "door" -> "oak_door";
            case "trapdoor" -> "oak_trapdoor";
            case "wood" -> shape.equals("axis") ? "birch_log" : "oak_planks";
            case "stone" -> "stone";
            case "metal" -> "iron_block";
            case "earth" -> "dirt";
            case "hay", "thatch" -> "hay_block";
            case "moss" -> "moss_block";
            case "glass" -> "white_stained_glass";
            case "pane" -> "white_stained_glass_pane";
            case "sand" -> "sand";
            default -> throw new IllegalArgumentException("Unknown material: " + material);
        };
        var base = registry.method_10250(baseId) ? registry.method_10223(baseId)
                : registry.method_10223(class_2960.method_60655("minecraft", fallback));
        var settings = class_2251.method_9630(base);
        var links = THATCH.get(id);
        // Waxed blocks use the non-weathering shapes, just as in Hearth & Timber.
        boolean weathering = links != null && !links.waxed().equals("-");
        Supplier<class_2248> next = !weathering || links.next().equals("-") ? null : () -> thatchTarget(links.next());
        var block = switch (shape) {
            case "cube" -> weathering ? new WeatheringThatchBlock(settings.method_9640(), next) : new class_2248(settings);
            case "slab" -> weathering ? new WeatheringThatchSlab(settings.method_9640(), next) : new class_2482(settings);
            case "stairs" -> weathering ? new WeatheringThatchStairs(base::method_9564, settings.method_9640(), next)
                    : new Stairs(base.method_9564(), settings);
            case "axis" -> material.equals("hay") ? new class_2380(settings) : new class_2465(settings);
            case "door" -> new Door(settings.method_22488());
            case "trapdoor" -> new Trapdoor(settings.method_22488());
            case "glass" -> new class_2506(class_1767.field_7952, settings.method_22488());
            case "pane" -> new class_2504(class_1767.field_7952, settings.method_22488());
            case "sand" -> new class_8812(new class_8805(0xc3a272), settings);
            default -> throw new IllegalArgumentException("Unknown block shape: " + shape);
        };
        class_2378.method_10230(registry, id, block);
        class_2378.method_10230(class_7923.field_41178, id, new class_1747(block, new class_1792.class_1793()));
        var flammable = FlammableBlockRegistry.getDefaultInstance();
        switch (material) {
            case "wool", "burlap" -> flammable.add(block, 30, 60);
            case "wood" -> flammable.add(block, 5, shape.equals("axis") ? 5 : 20);
            case "hay", "thatch" -> flammable.add(block, 60, 20);
            default -> { }
        }
        if (shape.equals("glass") || shape.equals("pane")) TRANSLUCENT.add(block);
        if (shape.equals("door") || shape.equals("trapdoor")) CUTOUT.add(block);
    }

    private static final class Stairs extends class_2510 {
        Stairs(class_2680 base, class_2251 settings) { super(base, settings); }
    }

    private static final class Door extends class_2323 {
        Door(class_2251 settings) { super(class_8177.field_42823, settings); }
    }

    private static final class Trapdoor extends class_2533 {
        Trapdoor(class_2251 settings) { super(class_8177.field_42823, settings); }
    }
}
