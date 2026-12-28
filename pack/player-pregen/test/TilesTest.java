package saltimbocca.pregen;

import java.util.HashSet;
import java.util.List;
import saltimbocca.pregen.Tiles.Point;

public final class TilesTest {
    public static void main(String[] args) {
        var players = List.of(new Point(-25, 4), new Point(-21, 8), new Point(100, 100));
        var seen = new HashSet<Point>();
        Point tile;
        for (Point priority : players) {
        int lastDistance = 0;
        while ((tile = Tiles.pick(players, priority, 8, 32, p -> !seen.contains(p))) != null) {
            assert seen.add(tile);
            assert Math.floorMod(tile.x(), Tiles.WIDTH) == Tiles.HALF && Math.floorMod(tile.z(), Tiles.WIDTH) == Tiles.HALF;
            int distance = Math.max(Math.abs(tile.x() - priority.x()), Math.abs(tile.z() - priority.z()));
            assert distance >= lastDistance;
            lastDistance = distance;
            for (int x = -Tiles.HALF; x <= Tiles.HALF; x++) for (int z = -Tiles.HALF; z <= Tiles.HALF; z++) {
                int nearest = Integer.MAX_VALUE;
                for (var player : players) {
                    nearest = Math.min(nearest, Math.max(Math.abs(tile.x() + x - player.x()), Math.abs(tile.z() + z - player.z())));
                }
                assert nearest > 8 && nearest <= 32;
            }
        }
        }
        assert !seen.isEmpty();
        assert Tiles.pick(players, players.getFirst(), 32, 32, p -> true) == null;
        Point a = new Point(-100, 0), b = new Point(100, 0);
        assert Tiles.pick(List.of(a, b), a, 8, 32, p -> true).x() < 0;
        assert Tiles.pick(List.of(a, b), b, 8, 32, p -> true).x() > 0;
        System.out.println("Tile tests passed: " + seen.size() + " distinct tiles");
    }
}
