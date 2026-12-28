package probe

import com.uroboros.calculator.calculate

private fun applyOp(op: String, a: Int, b: Int): Int = when (op) {
    "+" -> Math.addExact(a, b)
    "-" -> Math.subtractExact(a, b)
    "*" -> Math.multiplyExact(a, b)
    else -> error("unknown operation")
}

/** Только для испытания собранного локально каталога. В окно Windows не входит. */
fun main() {
    val args = requireNotNull(readLine()).split(' ')
    require(args.size in setOf(8, 11, 13))
    val (id, slots, op) = args
    val (a, b, outer, axis, inner) = args.slice(3..7).map(String::toInt)
    val join = args.drop(8)
    require(join.isEmpty() || (join.size in setOf(3, 5) && join[0] in setOf("left", "right")))
    val bind = slots.map { it.digitToInt() }
    val lines = System.out.bufferedWriter()
    generateSequence(::readLine).forEach { line ->
        val x = line.split(' ').map(String::toInt)
        require(x.size in 3..4 && x.all { it in -100..100 })
        val large = calculate(id, bind.map { x[it] })
        val base = if (join.isEmpty()) large else {
            val small = if (join.size == 3) x[join[2].toInt()]
                else applyOp(join[2], x[join[3].toInt()], x[join[4].toInt()])
            if (join[0] == "left") applyOp(join[1], large, small)
            else applyOp(join[1], small, large)
        }
        val part = applyOp(op, x[a], x[b])
        val value = if (part >= outer && x[axis] >= inner) Math.subtractExact(base, 4) else base
        lines.write("$base $value\n")
    }
    lines.flush()
}
