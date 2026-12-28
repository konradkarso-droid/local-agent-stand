import com.uroboros.will.tasks.Formula;
import com.uroboros.calculator.CompiledRulesKt;
import java.util.AbstractList;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;

/** Separate JVM. Sample two-leaf observations OR check the compiled application. */
class TermCheck {
    // Observe the public input list at the boundary, without instrumenting Term or
    // recording the Boolean result. The request comes from the search, not this reader.
    private static void observe(String[] args) {
        String id = args[1];
        if (!id.matches("[0-2a-d]{7}") || id.chars().filter(c -> c >= 'a').distinct().count() != 4)
            throw new IllegalArgumentException(id);
        var stack = new ArrayDeque<Formula.Term>();
        for (char c : id.toCharArray()) {
            if (c >= 'a') stack.push(new Formula.Term(c, null, null));
            else {
                var b = stack.pop();
                stack.push(new Formula.Term("+-*".charAt(c - '0'), stack.pop(), b));
            }
        }
        if (stack.size() != 1) throw new IllegalArgumentException(id);
        var root = stack.pop();
        var x = new ArrayList<Integer>();
        for (int i = 2; i < 6; i++) {
            int value = Integer.parseInt(args[i]);
            if (value < -100 || value > 100) throw new IllegalArgumentException(args[i]);
            x.add(value);
        }
        int goal = Integer.parseInt(args[6]);
        var reads = new StringBuilder();
        boolean bit = args[0].equals("--presence");
        root.fits(new AbstractList<Integer>() {
            public Integer get(int i) {
                if (!bit || (i == 0 && reads.isEmpty())) reads.append((char) ('a' + i));
                return x.get(i);
            }
            public int size() { return x.size(); }
        }, goal);
        System.out.println("tree " + String.join(" ", java.util.Arrays.copyOfRange(args, 1, 7))
                + " " + root.value(x) + " " + (bit ? (reads.isEmpty() ? "!a" : "+a") : reads));
    }

    private static void samples() {
        var a = new Formula.Term('a', null, null);
        var b = new Formula.Term('b', null, null);
        for (int tag = 0; tag < 3; tag++) {
            var term = new Formula.Term("+-*".charAt(tag), a, b);
            for (var pair : List.of(List.of(7, 3), List.of(4, 0))) {
                int value = term.value(pair);
                for (int target : pair.get(1) == 0 ? new int[]{0, 1} : new int[]{4, 10, 21, 22}) {
                    System.out.printf("%d %d %d %d %d %d%n", tag, pair.get(0), pair.get(1),
                            value, target, term.fits(pair, target) ? 1 : 0);
                }
            }
        }
    }

    // Independent stack evaluator. Read postfix IDs only, never inspect a generated expression.
    private static int expected(String id, List<Integer> inputs) {
        int[] stack = new int[4];
        int top = 0;
        for (int i = 0; i < id.length(); i++) {
            char c = id.charAt(i);
            if (c >= 'a' && c <= 'd') {
                stack[top++] = inputs.get(c - 'a');
                continue;
            }
            int right = stack[--top];
            int left = stack[--top];
            stack[top++] = switch (c) {
                case '+' -> Math.addExact(left, right);
                case '-' -> Math.subtractExact(left, right);
                case '*' -> Math.multiplyExact(left, right);
                default -> throw new AssertionError(id);
            };
        }
        if (top != 1) throw new AssertionError(id);
        return stack[0];
    }

    private static final class Meter extends AbstractList<Integer> {
        private final List<Integer> inputs;
        long reads;
        Meter(List<Integer> inputs) { this.inputs = inputs; }
        public int size() { return inputs.size(); }
        public Integer get(int i) { reads++; return inputs.get(i); }
    }

    private static void checkCatalogue(int n) {
        int[] domain = {-100, -5, -1, 0, 1, 2, 100};
        int count = 1;
        for (int i = 0; i < n; i++) count *= domain.length;
        var catalogue = Formula.Companion.all(n);
        if (catalogue.size() != (n == 3 ? 26 : 266)) throw new AssertionError("catalogue");
        long rows = 0, reads = 0;
        for (int i = 0; i < count; i++) {
            var x = new ArrayList<Integer>();
            for (int j = 0, k = i; j < n; j++, k /= domain.length) x.add(domain[k % domain.length]);
            var measured = new Meter(x);
            for (var formula : catalogue) {
                String id = formula.getId();
                int y = expected(id, x);
                Formula.Term root = formula.getRoot();
                if (y != root.value(x) || y != CompiledRulesKt.calculate(id, x)
                        || !root.fits(measured, y) || root.fits(measured, y - 1L) || root.fits(measured, y + 1L)
                        || root.fits(measured, Integer.MAX_VALUE) || root.fits(measured, Integer.MIN_VALUE))
                    throw new AssertionError(id + " " + x);
                rows++;
            }
            reads += measured.reads;
        }
        System.out.printf("inputs=%d rules=%d cases=%d goals=%d accesses=%d%n", n, catalogue.size(), rows, 5 * rows, reads);
    }

    public static void main(String[] args) {
        if (args.length == 6 && args[0].equals("--sweep")) {
            for (int a = 0; a < 3; a++) for (int b = 0; b < 3; b++) for (int c = 0; c < 3; c++)
                observe(new String[]{"--observe", "ab" + a + "cd" + b + c,
                        args[1], args[2], args[3], args[4], args[5]});
        } else if (args.length == 7 && (args[0].equals("--observe") || args[0].equals("--presence"))) {
            observe(args);
        } else if (args.length == 1 && args[0].equals("--sample")) {
            samples();
        } else if (args.length == 0) {
            checkCatalogue(3);
            checkCatalogue(4);
        } else {
            throw new IllegalArgumentException("Expected --observe or --presence ID A B C D GOAL, --sweep A B C D GOAL, --sample or no arguments");
        }
    }
}
