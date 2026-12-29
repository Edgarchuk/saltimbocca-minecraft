import java.util.List;
import net.fabricmc.api.DedicatedServerModInitializer;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import earth.terrarium.chipped.common.registry.ModRecipeTypes;
import net.minecraft.*;

public final class ReclaimedProbe implements DedicatedServerModInitializer {
    public void onInitializeServer() {
        ServerLifecycleEvents.SERVER_STARTED.register(server -> {
            var items = class_7923.field_41178;
            var blocks = class_7923.field_41175;
            var sources = blocks.method_10235().stream().map(Object::toString)
                .filter(id -> id.startsWith("meadow:") && id.contains("reclaimed"))
                .sorted().toList();
            System.out.println("RECLAIMED sources=" + sources);
            for (String id : sources) {
                var item = items.method_10223(class_2960.method_60654(id));
                var input = new class_1799(item);
                var results = server.method_3772().method_8132(ModRecipeTypes.WORKBENCH.get(),
                    class_9694.method_59986(1, 1, List.of(input)), server.method_30002()).stream()
                    .flatMap(recipe -> recipe.comp_1933().getResults(input))
                    .map(stack -> items.method_10221(stack.method_7909()).toString())
                    .filter(result -> !result.equals(id)).distinct().sorted().toList();
                System.out.printf("RECLAIMED workbench=%s outputs=%s%n", id, results);
            }
            var existing = java.util.stream.Stream.concat(blocks.method_10235().stream(), items.method_10235().stream())
                .map(Object::toString)
                .filter(id -> (id.contains("reclaimed_pine") && !id.startsWith("meadow:"))
                    || id.startsWith("saltimbocca_chipped_reclaimed_pine:"))
                .distinct().sorted().toList();
            System.out.println("RECLAIMED existing=" + existing);
            System.out.println("RECLAIMED DONE");
            server.method_3747(false);
        });
    }
}
