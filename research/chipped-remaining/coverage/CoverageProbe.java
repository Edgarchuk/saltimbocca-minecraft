import java.util.*;
import net.fabricmc.api.DedicatedServerModInitializer;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import earth.terrarium.chipped.common.registry.ModRecipeTypes;
import net.minecraft.*;

public final class CoverageProbe implements DedicatedServerModInitializer {
    public void onInitializeServer() {
        ServerLifecycleEvents.SERVER_STARTED.register(server -> {
            var items = class_7923.field_41178;
            var blocks = class_7923.field_41175;
            var manager = server.method_3772();
            var type = ModRecipeTypes.WORKBENCH.get();
            var filter = java.util.regex.Pattern.compile(System.getProperty("coverage.ids"));
            var itemIds = new HashSet<>(items.method_10235());
            for (var id : blocks.method_10235().stream().sorted(Comparator.comparing(Object::toString)).toList()) {
                String key = id.toString();
                if (key.startsWith("everycomp:") || key.startsWith("stonezone:") || key.startsWith("saltimbocca_chipped")) {
                    System.out.printf("COVERAGE-REGISTRY %s %s%n", key, itemIds.contains(id));
                }
                if (!filter.matcher(key).matches()) continue;
                System.out.printf("COVERAGE-BASE %s %s%n", key, itemIds.contains(id));
                if (!itemIds.contains(id)) continue;
                var stack = new class_1799(items.method_10223(id));
                var matches = manager.method_17877(type, class_9694.method_59986(1,1,List.of(stack)), server.method_30002());
                for (var recipe : matches) {
                    var results = recipe.comp_1933().getResults(stack)
                        .map(s -> items.method_10221(s.method_7909()).toString())
                        .filter(s -> !s.equals(key)).distinct().sorted().toList();
                    boolean reversible = !results.isEmpty() && results.stream().allMatch(result -> {
                        var variant = new class_1799(items.method_10223(class_2960.method_60654(result)));
                        return manager.method_17877(type, class_9694.method_59986(1,1,List.of(variant)), server.method_30002())
                            .stream().flatMap(r -> r.comp_1933().getResults(variant))
                            .anyMatch(s -> items.method_10221(s.method_7909()).equals(id));
                    });
                    System.out.printf("COVERAGE-RECIPE %s %s %d %s %s%n", key, recipe.comp_1932(), results.size(), reversible, String.join(",", results));
                }
            }
            System.out.println("COVERAGE-DONE");
            server.method_3747(false);
        });
    }
}
