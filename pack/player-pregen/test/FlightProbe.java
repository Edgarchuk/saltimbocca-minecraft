package saltimbocca.pregen.test;

import carpet.CarpetSettings;
import carpet.fakes.ServerPlayerInterface;
import carpet.patches.EntityPlayerMPFake;
import java.util.ArrayList;
import java.util.Collections;
import java.nio.file.Files;
import java.nio.file.Path;
import net.fabricmc.api.DedicatedServerModInitializer;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.minecraft.class_1934;
import net.minecraft.class_243;
import net.minecraft.class_2561;
import net.minecraft.server.MinecraftServer;
import org.slf4j.LoggerFactory;

/** Test-only: run in a loopback-only disposable instance, never on a live world. */
public final class FlightProbe implements DedicatedServerModInitializer {
    private static final String[] NAMES = {"PregenTestEast", "PregenTestWest"};
    private static final float[] YAW = {-90, 90};
    private static final int RUN_TICKS = 1200;
    private final ArrayList<Double> samples = new ArrayList<>();
    private int flightStart;
    private long startTick;
    private long startFlight;
    private boolean departed;
    private boolean spawned;

    @Override public void onInitializeServer() {
        if (!Files.isRegularFile(Path.of(".saltimbocca-disposable-flight-test"))) {
            throw new IllegalStateException("Flight probe requires a disposable world marker");
        }
        ServerTickEvents.START_SERVER_TICK.register(server -> startTick = System.nanoTime());
        ServerTickEvents.END_SERVER_TICK.register(this::tick);
    }

    private void tick(MinecraftServer server) {
        int tick = server.method_3780();
        var log = LoggerFactory.getLogger("flight-probe");
        var list = server.method_3760();
        if (tick >= 160 && !spawned) {
            spawned = true;
            CarpetSettings.allowSpawningOfflinePlayers = true;
            var dimension = server.method_30002().method_27983();
            for (int i = 0; i < NAMES.length; i++) {
                if (!EntityPlayerMPFake.createFake(NAMES[i], server, new class_243(0, 306, 0), YAW[i], 0,
                        dimension, class_1934.field_9220, true)) {
                    throw new IllegalStateException("Cannot spawn " + NAMES[i]);
                }
            }
        }
        if (!spawned) return;
        if (flightStart == 0 && list.method_14566(NAMES[0]) != null && list.method_14566(NAMES[1]) != null) {
            flightStart = tick;
            startFlight = System.nanoTime();
            for (String name : NAMES) {
                var actions = ((ServerPlayerInterface) list.method_14566(name)).getActionPack();
                actions.setForward(1f);
            }
            log.info("FLIGHT START: two creative flying players, east and west");
        }
        if (flightStart == 0) return;
        int elapsed = tick - flightStart;
        if (!departed) {
            samples.add((System.nanoTime() - startTick) / 1e6);
            if (elapsed % 100 == 0 || elapsed >= RUN_TICKS) {
                for (String name : NAMES) {
                    var bot = list.method_14566(name);
                    if (bot != null) log.info("FLIGHT POS ticks={} player={} x={} y={} z={}", elapsed, name,
                        Math.round(bot.method_23317()), Math.round(bot.method_23318()), Math.round(bot.method_23321()));
                }
            }
            if (elapsed >= RUN_TICKS) {
                departed = true;
                Collections.sort(samples);
                double seconds = (System.nanoTime() - startFlight) / 1e9;
                long over50 = samples.stream().filter(m -> m > 50).count();
                log.info("FLIGHT RESULT ticks={} seconds={} tps={} median={} p95={} max={} over50={}", elapsed,
                    seconds, elapsed / seconds, samples.get(samples.size() / 2), samples.get(samples.size() * 95 / 100),
                    samples.getLast(), over50);
                for (String name : NAMES) {
                    if (list.method_14566(name) instanceof EntityPlayerMPFake bot) {
                        bot.kill(class_2561.method_43470("Flight test ended"));
                    }
                }
                log.info("FLIGHT DEPARTED: observing 15 seconds of idle server ticks");
            }
        }
        if (departed && elapsed >= RUN_TICKS + 300) {
            log.info("FLIGHT TEST COMPLETE");
            server.method_3747(false);
        }
    }
}
