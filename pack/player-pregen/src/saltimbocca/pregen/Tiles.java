package saltimbocca.pregen;

import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.function.Predicate;

final class Tiles {
    static final int WIDTH = 5;
    static final int HALF = WIDTH / 2;
    record Point(int x, int z) {}

    private static int distance(Point a, Point b) {
        return Math.max(Math.abs(a.x - b.x), Math.abs(a.z - b.z));
    }

    static Point pick(List<Point> players, Point priority, int inner, int outer, Predicate<Point> allowed) {
        Set<Point> candidates = new HashSet<>();
        for (int x = Math.floorDiv(priority.x - outer, WIDTH); x <= Math.floorDiv(priority.x + outer, WIDTH); x++) {
            for (int z = Math.floorDiv(priority.z - outer, WIDTH); z <= Math.floorDiv(priority.z + outer, WIDTH); z++) {
                candidates.add(new Point(x * WIDTH + HALF, z * WIDTH + HALF));
            }
        }
        return candidates.stream().filter(t -> rank(t, players) > inner + HALF && distance(t, priority) <= outer - HALF)
            .filter(allowed).min(Comparator.comparingInt((Point t) -> distance(t, priority))
                .thenComparingInt(Point::x).thenComparingInt(Point::z)).orElse(null);
    }

    private static int rank(Point tile, List<Point> players) {
        return players.stream().mapToInt(p -> distance(tile, p)).min().orElse(Integer.MAX_VALUE);
    }
}
