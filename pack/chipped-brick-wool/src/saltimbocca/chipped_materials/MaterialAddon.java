package saltimbocca.chipped_materials;

import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.registry.FlammableBlockRegistry;
import net.minecraft.class_1747;
import net.minecraft.class_1792;
import net.minecraft.class_2248;
import net.minecraft.class_2378;
import net.minecraft.class_2960;
import net.minecraft.class_4970;
import net.minecraft.class_7923;

public final class MaterialAddon implements ModInitializer {
    private static final String MOD_ID = "saltimbocca_chipped_materials";

    @Override public void onInitialize() {
        register("offset_blue_bricks", "bricks");
        var wool = register("knitted_tweed_wool", "white_wool");
        FlammableBlockRegistry.getDefaultInstance().add(wool, 30, 60);
    }

    // Fabric intermediary names for Minecraft 1.21.1, as in the other local Saltimbocca mods.
    private static class_2248 register(String name, String vanillaMaterial) {
        var id = class_2960.method_60655(MOD_ID, name);
        var base = class_7923.field_41175.method_10223(class_2960.method_60655("minecraft", vanillaMaterial));
        var block = class_2378.method_10230(class_7923.field_41175, id,
                new class_2248(class_4970.class_2251.method_9630(base)));
        class_2378.method_10230(class_7923.field_41178, id, new class_1747(block, new class_1792.class_1793()));
        return block;
    }
}
