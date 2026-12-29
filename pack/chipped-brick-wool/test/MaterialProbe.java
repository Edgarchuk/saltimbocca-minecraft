package saltimbocca.chipped_materials;

import java.util.List;
import java.util.Set;
import java.util.stream.Collectors;
import earth.terrarium.chipped.common.registry.ModRecipeTypes;
import net.fabricmc.api.DedicatedServerModInitializer;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.minecraft.class_1799;
import net.minecraft.class_2960;
import net.minecraft.class_7923;
import net.minecraft.class_9694;
import net.minecraft.server.MinecraftServer;

public final class MaterialProbe implements DedicatedServerModInitializer {
    @Override public void onInitializeServer() {
        ServerLifecycleEvents.SERVER_STARTED.register(server -> {
            checkPair(server, "lilis_pottery:blue_bricks", "saltimbocca_chipped_materials:offset_blue_bricks");
            checkPair(server, "meadow:tweed_wool", "saltimbocca_chipped_materials:knitted_tweed_wool");
            verifyVanilla(server, "minecraft:bricks", "chipped:offset_bricks_bricks");
            verifyVanilla(server, "minecraft:white_wool", "chipped:knitted_white_wool");
            var aspen = results(server, "bloomingnature:aspen_planks");
            if (!aspen.contains("everycomp:ch/bloomingnature/herringbone_aspen_planks")) {
                throw new AssertionError("Wood Good aspen recipe unavailable: " + aspen);
            }
            var slate = results(server, "bloomingnature:slate");
            if (!slate.contains("stonezone:ch/bloomingnature/small_slate_bricks")) {
                throw new AssertionError("Stone Zone slate recipe unavailable: " + slate);
            }
            System.out.println("MATERIAL PROBE PASS: both directions, vanilla palettes and Every Compat still work");
        });
    }

    private static void checkPair(MinecraftServer server, String base, String variant) {
        var group = Set.of(base, variant);
        for (var input : group) {
            var actual = results(server, input);
            if (!actual.equals(group)) throw new AssertionError(input + " produced " + actual);
        }
    }

    private static void verifyVanilla(MinecraftServer server, String input, String expected) {
        var actual = results(server, input);
        if (!actual.contains(expected) || actual.stream().anyMatch(id -> id.startsWith("saltimbocca_chipped_materials:"))) {
            throw new AssertionError("Vanilla palette changed: " + input + " produced " + actual);
        }
    }

    private static Set<String> results(MinecraftServer server, String input) {
        var items = class_7923.field_41178;
        var pair = input.split(":", 2);
        var id = class_2960.method_60655(pair[0], pair[1]);
        if (!items.method_10250(id)) throw new AssertionError("Missing item: " + input);
        var stack = new class_1799(items.method_10223(id));
        var grid = class_9694.method_59986(1, 1, List.of(stack));
        return server.method_3772().method_8132(ModRecipeTypes.WORKBENCH.get(), grid, server.method_30002())
                .orElseThrow(() -> new AssertionError("Missing Chipped recipe: " + input)).comp_1933()
                .getResults(stack).map(s -> items.method_10221(s.method_7909()).toString()).collect(Collectors.toSet());
    }
}
