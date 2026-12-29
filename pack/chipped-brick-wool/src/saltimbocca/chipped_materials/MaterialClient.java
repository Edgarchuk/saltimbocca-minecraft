package saltimbocca.chipped_materials;

import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.blockrenderlayer.v1.BlockRenderLayerMap;
import net.minecraft.class_1921;

public final class MaterialClient implements ClientModInitializer {
    @Override public void onInitializeClient() {
        for (var block : MaterialAddon.translucent()) {
            BlockRenderLayerMap.INSTANCE.putBlock(block, class_1921.method_23583());
        }
        for (var block : MaterialAddon.cutout()) {
            BlockRenderLayerMap.INSTANCE.putBlock(block, class_1921.method_23581());
        }
    }
}
