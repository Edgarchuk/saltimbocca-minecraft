package saltimbocca.pregen;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.concurrent.TimeUnit;
import net.fabricmc.api.DedicatedServerModInitializer;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.minecraft.server.MinecraftServer;
import org.popcraft.chunky.Chunky;
import org.popcraft.chunky.ChunkyProvider;
import org.popcraft.chunky.GenerationTask;
import org.popcraft.chunky.Selection;
import org.popcraft.chunky.platform.Border;
import org.popcraft.chunky.util.Parameter;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public final class PlayerPregen implements DedicatedServerModInitializer {
    private static final Logger LOG = LoggerFactory.getLogger("saltimbocca-player-pregen");
    private static final String WORLD = "minecraft:overworld";
    private static final Path PAUSE = Path.of("config", "saltimbocca-player-pregen.pause");
    private static final long FREE_MIN = 20L << 30;
    private static final int OUTER = 32;
    private int playerCursor;
    private final LinkedHashMap<Tiles.Point, Boolean> completed = new LinkedHashMap<>();
    private int ticks;
    private long nextTask;
    private long nextDiskCheck;
    private boolean diskOk;
    private boolean stopped;
    private boolean hooksFailed;
    private GenerationTask owned;
    private Tiles.Point ownedTile;
    private long removedAt;

    @Override public void onInitializeServer() {
        LOG.info("Player-centered Chunky scheduler installed (Overworld, 5x5 tiles, 32-chunk outer limit, round robin)");
        ServerTickEvents.END_SERVER_TICK.register(server -> {
            if (hooksFailed || ++ticks % 20 != 0) return;
            try {
                tick(server);
            } catch (RuntimeException | LinkageError e) {
                if (owned != null) owned.stop(false);
                hooksFailed = true;
                LOG.error("Automatic Chunky scheduler disabled until restart", e);
            }
        });
    }

    private void tick(MinecraftServer server) {
        var mainWorld = server.method_30002(); // MinecraftServer#getOverworld (Fabric intermediary 1.21.1)
        var players = new ArrayList<Tiles.Point>();
        for (var player : server.method_3760().method_14571()) { // getPlayerManager().getPlayerList()
            if (player.method_37908() != mainWorld || player.method_7325()) continue; // getWorld(), isSpectator()
            var pos = player.method_31476(); // getChunkPos()
            players.add(new Tiles.Point(pos.field_9181, pos.field_9180)); // x, z
        }
        long now = System.nanoTime();
        if (nextDiskCheck == 0 || now - nextDiskCheck >= 0) {
            nextDiskCheck = now + TimeUnit.SECONDS.toNanos(30);
            try {
                diskOk = Files.getFileStore(Path.of(".")).getUsableSpace() >= FREE_MIN;
            } catch (IOException e) {
                diskOk = false;
            }
        }
        Chunky chunky = ChunkyProvider.get();
        var running = chunky.getGenerationTasks();
        var paused = Files.exists(PAUSE);
        var lag = server.method_54832(); // getAverageTickTime(), milliseconds
        if (owned != null && running.get(WORLD) != owned) {
            // Chunky can remove a scheduled task before its async chunk callbacks finish.
            if (removedAt == 0) removedAt = now;
            if (!stopped && owned.getCount() >= Tiles.WIDTH * Tiles.WIDTH) {
                completed.put(ownedTile, true);
                if (completed.size() > 16384) completed.pollFirstEntry();
                LOG.info("Finished Chunky tile ({}, {})", ownedTile.x(), ownedTile.z());
                owned = null;
            } else if (stopped || now - removedAt >= TimeUnit.SECONDS.toNanos(90)) {
                owned = null;
            }
        }
        boolean manual = running.values().stream().anyMatch(task -> task != owned)
            || !chunky.getTrimTasks().isEmpty();
        if (players.isEmpty() || paused || !diskOk || manual || lag >= 40f) {
            if (owned != null && !stopped && running.get(WORLD) == owned) {
                owned.stop(false);
                stopped = true;
                LOG.info("Paused automatic Chunky tile (players={}, operator pause={}, disk OK={}, other task={}, MSPT={})",
                    players.size(), paused, diskOk, manual, lag);
            }
            nextTask = now + TimeUnit.SECONDS.toNanos(lag >= 40f ? 45 : 15);
            return;
        }
        if (owned != null || (nextTask != 0 && now - nextTask < 0) || lag >= 30f) return;
        int inner = server.method_3760().method_14568(); // getViewDistance(), not simulation distance
        var world = chunky.getServer().getWorld(WORLD).orElseThrow();
        var border = world.getWorldBorder();
        Tiles.Point tile = null;
        for (int i = 0; i < players.size() && tile == null; i++) {
            var player = players.get(Math.floorMod(playerCursor++, players.size()));
            tile = Tiles.pick(players, player, inner, OUTER, t -> !completed.containsKey(t) && within(t, border));
        }
        nextTask = now + TimeUnit.SECONDS.toNanos(5);
        if (tile == null) return;
        // Construct a pinned Chunky 1.4.23 task directly so ownership is by instance, never by world name alone.
        var selection = Selection.builder(chunky, world).shape("square").pattern(Parameter.of("concentric"))
            .center(tile.x() * 16 + 8, tile.z() * 16 + 8).radius(Tiles.HALF * 16).build();
        var task = new GenerationTask(chunky, selection);
        if (running.putIfAbsent(WORLD, task) != null) return;
        owned = task;
        ownedTile = tile;
        stopped = false;
        removedAt = 0;
        try {
            chunky.getScheduler().runTask(task);
        } catch (RuntimeException e) {
            running.remove(WORLD, task);
            throw e;
        }
    }

    private static boolean within(Tiles.Point tile, Border border) {
        var center = border.getCenter();
        return Math.abs(tile.x() * 16 + 8 - center.getX()) + Tiles.WIDTH * 8 <= border.getRadiusX()
            && Math.abs(tile.z() * 16 + 8 - center.getZ()) + Tiles.WIDTH * 8 <= border.getRadiusZ();
    }
}
