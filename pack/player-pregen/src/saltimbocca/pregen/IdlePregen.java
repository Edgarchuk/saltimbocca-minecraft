package saltimbocca.pregen;

import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.concurrent.TimeUnit;
import net.fabricmc.api.DedicatedServerModInitializer;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.minecraft.server.MinecraftServer;
import org.popcraft.chunky.ChunkyProvider;
import org.popcraft.chunky.GenerationTask;
import org.popcraft.chunky.Selection;
import org.popcraft.chunky.util.Parameter;
import org.slf4j.LoggerFactory;

public final class IdlePregen implements DedicatedServerModInitializer {
    private static final String WORLD = "minecraft:overworld";
    private static final int RADIUS = 1024;
    private static final long FREE_MIN = 20L << 30;
    private static final long WAIT = TimeUnit.SECONDS.toNanos(60);
    private static final Path PAUSE = Path.of("config", "saltimbocca-idle-pregen.pause");
    private static final Path TARGET = Path.of("config", "saltimbocca-idle-pregen.target");
    private static final Path DONE = Path.of("config", "saltimbocca-idle-pregen.done");
    private static final org.slf4j.Logger LOG = LoggerFactory.getLogger("saltimbocca-idle-pregen");
    private GenerationTask owned;
    private boolean pausing;
    private boolean done;
    private long emptySince;
    private long diskCheck;
    private boolean diskOk;
    private int ticks;

    @Override public void onInitializeServer() {
        LOG.info("Idle Chunky scheduler installed (60 seconds empty, spawn radius {} blocks)", RADIUS);
        ServerTickEvents.END_SERVER_TICK.register(server -> {
            if (done) return;
            try {
                tick(server);
            } catch (Exception | LinkageError e) {
                if (owned != null && !pausing) owned.stop(false);
                done = true;
                LOG.error("Idle Chunky scheduler stopped until restart", e);
            }
        });
    }

    private void tick(MinecraftServer server) throws java.io.IOException {
        boolean occupied = !server.method_3760().method_14571().isEmpty();
        long now = System.nanoTime();
        if (occupied) {
            emptySince = 0;
            if (owned != null) pause("player online");
        } else if (emptySince == 0) {
            emptySince = now;
        }
        if (++ticks % 20 != 0) return;
        if (Files.exists(DONE)) { done = true; return; }
        var chunky = ChunkyProvider.get();
        var running = chunky.getGenerationTasks();
        if (owned != null && running.get(WORLD) != owned) {
            if (!pausing && owned.isCancelled()) {
                Files.writeString(DONE, "Task ended. See Chunky log for final status.\n");
                done = true;
                LOG.info("Idle Chunky task ended; no more region tasks will be scheduled");
                return;
            }
            owned = null;
        }
        if (diskCheck == 0 || now - diskCheck >= 0) {
            diskCheck = now + TimeUnit.SECONDS.toNanos(15);
            diskOk = Files.getFileStore(Path.of(".")).getUsableSpace() >= FREE_MIN;
        }
        boolean manual = running.values().stream().anyMatch(task -> task != owned)
            || !chunky.getTrimTasks().isEmpty();
        if (Files.exists(PAUSE) || !diskOk || manual) {
            emptySince = 0;
            if (owned != null) pause("operator pause, disk reserve, or other Chunky task");
            return;
        }
        if (occupied || owned != null || emptySince == 0 || now - emptySince < WAIT) return;
        var world = chunky.getServer().getWorld(WORLD).orElseThrow();
        var saved = chunky.getTaskLoader().loadTask(world);
        int x, z;
        if (Files.exists(TARGET)) {
            var parts = Files.readString(TARGET).trim().split(" +");
            if (parts.length != 2) throw new IllegalStateException("Expected two block coordinates in " + TARGET);
            x = Integer.parseInt(parts[0]);
            z = Integer.parseInt(parts[1]);
        } else {
            if (saved.isPresent() && !saved.get().isCancelled()) {
                throw new IllegalStateException("Existing manual Overworld task is paused; leaving it untouched");
            }
            var spawn = world.getSpawn();
            x = (int) Math.floor(spawn.getX());
            z = (int) Math.floor(spawn.getZ());
            var pending = TARGET.resolveSibling(TARGET.getFileName() + ".tmp");
            Files.writeString(pending, x + " " + z + "\n");
            Files.move(pending, TARGET, StandardCopyOption.ATOMIC_MOVE);
        }
        var border = world.getWorldBorder();
        if (Math.abs(x - border.getCenter().getX()) + RADIUS > border.getRadiusX()
                || Math.abs(z - border.getCenter().getZ()) + RADIUS > border.getRadiusZ()) {
            throw new IllegalStateException("Idle Chunky target extends beyond world border");
        }
        GenerationTask task = null;
        if (saved.isPresent()) {
            var previous = saved.get();
            var s = previous.getSelection();
            if (s.centerX() == x && s.centerZ() == z && s.radiusX() == RADIUS && s.radiusZ() == RADIUS
                    && s.shape().equals("circle") && s.pattern().getType().equals("concentric")) {
                if (previous.isCancelled()) { done = true; return; }
                task = previous;
            } else if (!previous.isCancelled()) {
                throw new IllegalStateException("Saved Overworld task differs from the idle target; leaving it untouched");
            }
        }
        boolean resume = task != null;
        if (!resume) {
            var s = Selection.builder(chunky, world).shape("circle").pattern(Parameter.of("concentric"))
                .center(x, z).radius(RADIUS).build();
            task = new GenerationTask(chunky, s);
        }
        if (running.putIfAbsent(WORLD, task) != null) return;
        owned = task;
        pausing = false;
        try {
            chunky.getScheduler().runTask(task);
        } catch (RuntimeException e) {
            running.remove(WORLD, task);
            throw e;
        }
        LOG.info("{} idle Chunky task at ({}, {}), radius {} blocks, saved cursor {}",
            resume ? "Resumed" : "Started", x, z, RADIUS, task.getCount());
    }

    private void pause(String why) {
        if (pausing || ChunkyProvider.get().getGenerationTasks().get(WORLD) != owned) return;
        owned.stop(false);
        pausing = true;
        LOG.info("Paused idle Chunky task: {}", why);
    }
}
