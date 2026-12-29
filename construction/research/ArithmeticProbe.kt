// R35. Собственная фиксированная функция. Вход — только двенадцать целых чисел.
private fun intRow(v: List<Long>): String {
    val a = v[8].toInt()
    val b = v[9].toInt()
    val c = v[10].toInt()
    val d = v[11].toInt()
    val product = a*b
    val total = product+c
    if (d == 0) return "zero $product $total"
    val q = if (v[1] == 1L) Math.floorDiv(total, d) else total/d
    val r = if (v[1] == 1L) Math.floorMod(total, d) else total%d
    val piece = if (v[2] == 1L) r else q
    val boundary = v[4].toInt()
    val hit = if (v[3] == 1L) piece >= boundary else piece > boundary
    val value = if (hit) piece-v[5].toInt() else piece
    return "ok $product $total $q $r ${if (hit) 1 else 0} $value"
}

private fun longRow(v: List<Long>): String {
    val product = v[8]*v[9]
    val total = product+v[10]
    val d = v[11]
    if (d == 0L) return "zero $product $total"
    val q = if (v[1] == 1L) Math.floorDiv(total, d) else total/d
    val r = if (v[1] == 1L) Math.floorMod(total, d) else total%d
    val piece = if (v[2] == 1L) r else q
    val hit = if (v[3] == 1L) piece >= v[4] else piece > v[4]
    val value = if (hit) piece-v[5] else piece
    return "ok $product $total $q $r ${if (hit) 1 else 0} $value"
}

fun main() {
    val output = System.out.bufferedWriter()
    System.`in`.bufferedReader().forEachLine { line ->
        val v = line.split(' ').map(String::toLong)
        require(v.size == 12 && v[0] in listOf(32L, 64L))
        require((1..3).all { v[it] in 0L..1L } && v[6] <= v[7])
        val outside = (8..11).any { v[it] !in v[6]..v[7] ||
            (v[0] == 32L && v[it] !in Int.MIN_VALUE.toLong()..Int.MAX_VALUE.toLong()) }
        val trace = if (outside) "outside" else if (v[0] == 32L) intRow(v) else longRow(v)
        output.write(trace)
        output.newLine()
    }
    output.flush()
}
