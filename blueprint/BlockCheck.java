import com.uroboros.will.tasks.Formula;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.util.AbstractList;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Observe via the API only. The separate contract check also verifies the public tree. */
class BlockCheck {
    private static Method parser;

    private static Formula parse(String id, int n) throws ReflectiveOperationException {
        try {
            return (Formula) parser.invoke(Formula.Companion, id, n);
        } catch (InvocationTargetException e) {
            if (e.getCause() instanceof IllegalArgumentException) return null;
            throw e;
        }
    }

    private static class Watch extends AbstractList<Integer> {
        final List<Integer> inputs;
        int first = -1;
        boolean readA;
        int reads;
        Watch(List<Integer> x) { inputs = x; }
        public Integer get(int i) {
            reads++;
            if (first < 0) first = i;
            readA |= i == 0;
            return inputs.get(i);
        }
        public int size() { return inputs.size(); }
    }

    private static void observe(String id, List<Integer> x, int goal) throws ReflectiveOperationException {
        Formula f = parse(id, 4);
        if (f == null) throw new AssertionError(id);
        var direct = new Watch(x);
        var reverse = new Watch(x);
        int y = f.value(direct);
        f.fits(new com.uroboros.will.tasks.Example(reverse, goal));
        if (direct.first < 0) throw new AssertionError(id);
        System.out.printf("probe %s %d %d %d %d %d %d %s %s %s%n", id,
                x.get(0), x.get(1), x.get(2), x.get(3), goal, y,
                reverse.readA ? "+a" : "!a", direct.first == 0 ? "+a" : "!a",
                f.format(List.of("A", "B", "C", "D")));
    }

    private static void permutations(String prefix, String rest, List<Integer> x) throws ReflectiveOperationException {
        if (rest.isEmpty()) {
            observe("ab" + prefix.charAt(0) + "cd" + prefix.substring(1), x, 1);
            return;
        }
        for (char c : rest.toCharArray()) permutations(prefix + c, rest.replace("" + c, ""), x);
    }

    // Generate trees by combining any two available subexpressions. This oracle
    // never splits a postfix string or consults the application's catalogue.
    private record Part(String code, String label, int value) {}

    private static String postfix(Formula.Term t) {
        return t.getLeft() == null ? Character.toString(t.getSymbol())
            : postfix(t.getLeft()) + postfix(t.getRight()) + t.getSymbol();
    }

    private static long accesses;
    private static long calls;
    private static boolean contract;

    private static void trees(List<Part> pool, Set<String> seen, List<String> names,
                              List<Integer> x) throws ReflectiveOperationException {
        if (pool.size() == 1) {
            Part part = pool.get(0);
            String id = part.code();
            if (!seen.add(id)) return;
            int n = names.size();
            Formula f = parse(id, n);
            int y = part.value();
            if (f == null || !part.label().equals(f.format(names)) || f.value(x) != y
                    || !f.fits(new com.uroboros.will.tasks.Example(x, y))
                    || f.fits(new com.uroboros.will.tasks.Example(x, y + 1)))
                throw new AssertionError(id);
            if (contract) {
                if (!postfix(f.getRoot()).equals(id)) throw new AssertionError("structure " + id);
                for (int goal : new int[]{y, y + 1, y - 1, 0, 1, Integer.MIN_VALUE, Integer.MAX_VALUE}) {
                    var probe = new Watch(x);
                    if (f.fits(new com.uroboros.will.tasks.Example(probe, goal)) != (goal == y))
                        throw new AssertionError(id + " " + goal);
                    calls++;
                    accesses += probe.reads;
                }
            }
            for (String bad : List.of(id.replace('b', 'a'), id.substring(0, id.length() - 1), id + "%"))
                if (parse(bad, n) != null) throw new AssertionError(bad);
            return;
        }
        for (Part a : pool) for (Part b : pool) if (a != b) {
            var reduced = new ArrayList<>(pool);
            reduced.remove(a);
            reduced.remove(b);
            for (char op : "+-*".toCharArray()) {
                int y = switch (op) {
                    case '+' -> a.value() + b.value();
                    case '-' -> a.value() - b.value();
                    case '*' -> a.value() * b.value();
                    default -> throw new AssertionError(op);
                };
                reduced.add(new Part(a.code() + b.code() + op, "(" + a.label() + " " + op + " " + b.label() + ")", y));
                trees(reduced, seen, names, x);
                reduced.remove(reduced.size() - 1);
            }
        }
    }

    private static void verify() throws ReflectiveOperationException {
        for (int n : List.of(3, 4)) {
            var names = List.of("start", "end", "scale", "delta").subList(0, n);
            var x = List.of(-11, 0, 7, 23).subList(0, n);
            var leaves = new ArrayList<Part>();
            for (int i = 0; i < n; i++)
                leaves.add(new Part(Character.toString('a' + i), names.get(i), x.get(i)));
            var seen = new HashSet<String>();
            trees(leaves, seen, names, x);
            if (seen.size() != (n == 3 ? 108 : 3240)) throw new AssertionError(seen.size());
            System.out.printf("inputs=%d trees=%d rejection_checks=%d%n", n, seen.size(), 3 * seen.size());
        }
    }

    private static void verifyTrace(String path) throws Exception {
        for (String line : java.nio.file.Files.readAllLines(java.nio.file.Path.of(path))) {
            if (line.startsWith("reject ")) continue;
            String[] p = line.split(" ", 11);
            Formula f = parse(p[1], 4);
            var x = java.util.Arrays.stream(p, 2, 6).map(Integer::parseInt).toList();
            var direct = new Watch(x);
            var reverse = new Watch(x);
            f.value(direct);
            f.fits(new com.uroboros.will.tasks.Example(reverse, Integer.parseInt(p[6])));
            if (!p[8].equals(reverse.readA ? "+a" : "!a") || !p[9].equals(direct.first == 0 ? "+a" : "!a"))
                throw new AssertionError("trace " + p[1]);
        }
    }

    public static void main(String[] args) throws Exception {
        parser = Formula.Companion.getClass().getDeclaredMethod("parse", String.class, int.class);
        parser.setAccessible(true);
        var x = List.of(11, 13, 17, 19);
        if (args.length == 0) {
            for (String id : List.of("aa+b+c+", "ab+", "abc+")) {
                if (parse(id, 3) != null) throw new AssertionError(id);
                System.out.println("reject 3 " + id);
            }
            observe("ab+cd-*", x, 1);
        } else if (args.length == 1 && args[0].equals("--sweep")) {
            for (int a : x) for (int b : x) for (int c : x) for (int d : x) {
                if (a != b && a != c && a != d && b != c && b != d && c != d)
                    permutations("", "+-*", List.of(a, b, c, d));
            }
        } else if (args.length == 1 && args[0].equals("--verify")) {
            verify();
        } else if (args.length == 3 && args[0].equals("--contract")) {
            contract = true;
            if (args[1].equals("trace")) verifyTrace(args[2]);
            else if (!args[1].equals("behavior")) throw new IllegalArgumentException(args[1]);
            verify();
            System.out.printf("calls=%d accesses=%d%n", calls, accesses);
        } else throw new IllegalArgumentException("Expected no arguments, --verify, --sweep or --contract MODE TABLE");
    }
}
