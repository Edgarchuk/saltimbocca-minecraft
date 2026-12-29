import java.util.List;
import java.util.TreeSet;
import earth.terrarium.chipped.common.registry.ModRecipeTypes;
import net.fabricmc.api.DedicatedServerModInitializer;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.minecraft.*;

public final class CactusCoverageProbe implements DedicatedServerModInitializer {
    @Override public void onInitializeServer() {
        ServerLifecycleEvents.SERVER_STARTED.register(server -> {
            var blocks = class_7923.field_41175;
            var items = class_7923.field_41178;
            for (String path : List.of("cactus_planks", "cactus_door", "cactus_trapdoor", "cactus_window",
                    "aspen_planks", "aspen_door", "aspen_trapdoor", "slate")) {
                var id = class_2960.method_60655("bloomingnature", path);
                if (!blocks.method_10235().contains(id) || !items.method_10235().contains(id)) {
                    throw new IllegalStateException("Missing base: " + id);
                }
                var item = new class_1799(items.method_10223(id));
                var input = class_9694.method_59986(1, 1, List.of(item));
                var matched = server.method_3772().method_17877(ModRecipeTypes.WORKBENCH.get(), input, server.method_30002());
                var recipes = new TreeSet<String>();
                var results = new TreeSet<String>();
                for (var match : matched) {
                    recipes.add(match.comp_1932().toString());
                    match.comp_1933().getResults(item).map(stack -> items.method_10221(stack.method_7909()))
                        .filter(other -> !id.equals(other)).map(Object::toString).forEach(results::add);
                }
                System.out.printf("CACTUS-AUDIT base=%s registered=true recipes=%s alternatives=%d %s%n",
                    id, recipes, results.size(), path.startsWith("cactus_") ? results : "(control)");
            }
            for (String namespace : List.of("chipped", "everycomp", "stonezone", "saltimbocca_chipped_cactus")) {
                var registered = blocks.method_10235().stream().filter(id -> id.toString().startsWith(namespace + ":"));
                System.out.printf("CACTUS-AUDIT namespace=%s relevant_ids=%s%n", namespace, registered
                    .map(Object::toString).filter(id -> id.contains("cactus") || namespace.equals("saltimbocca_chipped_cactus"))
                    .sorted().toList());
            }
            System.out.println("CACTUS-AUDIT DONE");
        });
    }
}
