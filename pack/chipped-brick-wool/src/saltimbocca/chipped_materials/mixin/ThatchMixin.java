package saltimbocca.chipped_materials.mixin;

import net.minecraft.class_2248;
import saltimbocca.chipped_materials.MaterialAddon;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

@Mixin(targets = "net.satisfy.hearth_and_timber.core.block.IWeatheringThatch", remap = false)
public interface ThatchMixin {
    @Inject(method = "getWaxed", at = @At("HEAD"), cancellable = true)
    private static void saltimbocca$waxed(class_2248 block, CallbackInfoReturnable<class_2248> result) {
        var links = MaterialAddon.thatch(block);
        if (links != null) result.setReturnValue(MaterialAddon.thatchTarget(links.waxed()));
    }

    @Inject(method = "getPrevious", at = @At("HEAD"), cancellable = true)
    private static void saltimbocca$previous(class_2248 block, CallbackInfoReturnable<class_2248> result) {
        var links = MaterialAddon.thatch(block);
        if (links != null) result.setReturnValue(MaterialAddon.thatchTarget(links.previous()));
    }

    @Inject(method = "getVariant", at = @At("HEAD"), cancellable = true)
    private static void saltimbocca$fresh(class_2248 block, int stage, CallbackInfoReturnable<class_2248> result) {
        var links = MaterialAddon.thatch(block);
        if (links != null && stage == 0) result.setReturnValue(MaterialAddon.thatchTarget(links.fresh()));
    }
}
