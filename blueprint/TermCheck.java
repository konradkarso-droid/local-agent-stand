import com.uroboros.will.tasks.Formula;
import com.uroboros.calculator.CompiledRulesKt;
import java.util.ArrayList;
import java.util.List;

/** Separate JVM. Sample two-leaf observations OR check the compiled application. */
class TermCheck {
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

    private static void checkCatalogue(int n) {
        int[] domain = {-100, -5, -1, 0, 1, 2, 100};
        int count = 1;
        for (int i = 0; i < n; i++) count *= domain.length;
        var catalogue = Formula.Companion.all(n);
        if (catalogue.size() != (n == 3 ? 26 : 266)) throw new AssertionError("catalogue");
        long rows = 0;
        for (int i = 0; i < count; i++) {
            var x = new ArrayList<Integer>();
            for (int j = 0, k = i; j < n; j++, k /= domain.length) x.add(domain[k % domain.length]);
            for (var formula : catalogue) {
                String id = formula.getId();
                int y = expected(id, x);
                Formula.Term root = formula.getRoot();
                if (y != root.value(x) || y != CompiledRulesKt.calculate(id, x)
                        || !root.fits(x, y) || root.fits(x, y - 1L) || root.fits(x, y + 1L)
                        || root.fits(x, Integer.MAX_VALUE) || root.fits(x, Integer.MIN_VALUE))
                    throw new AssertionError(id + " " + x);
                rows++;
            }
        }
        System.out.printf("inputs=%d rules=%d cases=%d goals=%d%n", n, catalogue.size(), rows, 5 * rows);
    }

    public static void main(String[] args) {
        if (args.length == 1 && args[0].equals("--sample")) {
            samples();
        } else if (args.length == 0) {
            checkCatalogue(3);
            checkCatalogue(4);
        } else {
            throw new IllegalArgumentException("Expected --sample or no arguments");
        }
    }
}
