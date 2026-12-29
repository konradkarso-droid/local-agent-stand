// R25. Арифметическая проба штатного скомпилированного каталога на JVM.
import com.uroboros.calculator.CompiledRulesKt;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.util.ArrayList;

class DiscountProbe {
    public static void main(String[] args) throws Exception {
        var reader = new BufferedReader(new InputStreamReader(System.in));
        for (String line; (line = reader.readLine()) != null;) {
            String[] fields = line.split(" ");
            if (!fields[0].matches("[abcd+*-]{5}|[abcd+*-]{7}") ||
                fields.length != (fields[0].length()+3)/2)
                throw new IllegalArgumentException();
            var row = new ArrayList<Integer>();
            for (int i = 1; i < fields.length; i++) {
                int x = Integer.parseInt(fields[i]);
                if (x < -100 || x > 100) throw new IllegalArgumentException();
                row.add(x);
            }
            System.out.println(CompiledRulesKt.calculate(fields[0], row));
        }
    }
}
