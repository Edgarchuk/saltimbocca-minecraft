import java.util.*;
import net.fabricmc.api.DedicatedServerModInitializer;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import earth.terrarium.chipped.common.registry.ModRecipeTypes;
import net.minecraft.*;

public final class StoneProbe implements DedicatedServerModInitializer {
    private static boolean target(String id) {
        return id.contains("rubblestone") || id.contains("splitstone");
    }

    public void onInitializeServer() {
        ServerLifecycleEvents.SERVER_STARTED.register(server -> {
            var items = class_7923.field_41178;
            var blocks = class_7923.field_41175;
            var manager = server.method_3772();
            var type = ModRecipeTypes.WORKBENCH.get();
            manager.method_30027(type).stream().map(r -> r.comp_1932().toString()).sorted()
                .forEach(id -> System.out.println("STONE-WORKBENCH " + id));
            Set<String> sources = new TreeSet<>();
            for (var entry : List.of(items, blocks)) {
                for (var id : entry.method_10235().stream().map(Object::toString).sorted().toList()) {
                    if (target(id) || id.startsWith("saltimbocca_chipped_materials:")) {
                        System.out.println((entry == items ? "STONE-ITEM " : "STONE-BLOCK ") + id);
                    }
                    if (entry == items && ((target(id) && id.startsWith("hearth_and_timber:"))
                            || id.equals("bloomingnature:slate"))) sources.add(id);
                }
            }
            for (String id : sources) {
                var stack = new class_1799(items.method_10223(class_2960.method_60654(id)));
                var input = class_9694.method_59986(1, 1, List.of(stack));
                var matches = manager.method_17877(type, input, server.method_30002());
                System.out.printf("STONE-MATCH %s count=%d%n", id, matches.size());
                for (var recipe : matches) {
                    var results = recipe.comp_1933().getResults(stack)
                        .map(s -> items.method_10221(s.method_7909()).toString())
                        .filter(s -> !s.equals(id)).distinct().sorted().toList();
                    boolean reversible = !results.isEmpty() && results.stream().allMatch(result -> {
                        var variant = new class_1799(items.method_10223(class_2960.method_60654(result)));
                        return manager.method_17877(type, class_9694.method_59986(1, 1, List.of(variant)), server.method_30002())
                            .stream().flatMap(r -> r.comp_1933().getResults(variant))
                            .anyMatch(s -> items.method_10221(s.method_7909()).toString().equals(id));
                    });
                    System.out.printf("STONE-RESULT %s %s count=%d reversible=%s %s%n",
                        id, recipe.comp_1932(), results.size(), reversible, String.join(",", results));
                }
            }
            System.out.println("STONE-DONE");
            server.method_3747(false);
        });
    }
}
