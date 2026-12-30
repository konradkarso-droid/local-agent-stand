// Offline protocol. Shared lexical tables, separate segmentation and role binding.
private val dict = mutableMapOf<String, MutableMap<String,String>>()
private fun lookup(group:String, key:String) = dict[group]?.get(key)
private data class Field(val label:String, val n:Long, val unit:String?)

private fun fields(s:String):List<Field> {
    val words = s.split(" ").toMutableList()
    val result = mutableListOf<Field>()
    var prefix = mutableListOf<String>()
    var i = 0
    while (i < words.size) {
        val w = words[i++]
        var n = lookup("word",w)?.toLong()
        if (n != null && n >= 20 && i < words.size) {
            val small = lookup("word",words[i])?.toLong() ?: 0L
            if (small in 1..9) { n += small; i++ }
        }
        if (n == null && w.matches(Regex("[0-9]{1,6}"))) n = w.toLong()
        if (n == null) { prefix.add(w); continue }
        val unit = if (i < words.size) lookup("unit",words[i]) else null
        if (unit != null) i++
        result.add(Field(prefix.joinToString(" "),n,unit))
        prefix = mutableListOf()
    }
    require(result.isNotEmpty())
    if (prefix.isNotEmpty()) {
        val last = result.removeAt(result.lastIndex)
        require(last.label.isEmpty())
        result.add(last.copy(label=prefix.joinToString(" ")))
    }
    return result
}

private fun read(d:String, text:String):String {
    val stock = d=="S"
    val order = when(d) { "S" -> "bio"; "T" -> "vt"; else -> "pq" }
    val raw = text.lowercase().removePrefix("например, ").trim().trimEnd('.')
    val formula = Regex("([0-9]{1,6}) *\\+ *([0-9]{1,6}) *[−-] *([0-9]{1,6}) *= *([0-9]{1,6})")
    val parts = if (stock && formula.matches(raw)) {
        val (a,b,c,t)=formula.matchEntire(raw)!!.destructured
        listOf("было $a","пришло $b","списали $c","итог $t")
    } else raw.split(Regex("\\s*(?:[,;]|→|\\bи\\b)\\s*"))
    val data = mutableMapOf<String,Long>()
    var measure:String? = null
    for (f in parts.dropLast(1).flatMap(::fields)) {
        val label = f.label.replace(Regex("^(на склад |со склада |затем |сначала |всего )"),"")
            .replace(Regex(" (на склад|со склада|затем|сначала)$"),"")
        val dim = lookup("dim",f.unit ?: "")
        val role = when {
            label=="по" && d=="B" && f.unit=="руб" && "q" in data -> "p"
            label=="в наличии" && stock -> "b"
            label.isEmpty() && !stock -> dim
            dim!=null && lookup("context",label)==dim -> dim
            else -> lookup("name",label)
        }
        require(role!=null && role in order && role !in data)
        if (f.unit!=null) {
            if (stock) {
                require(f.unit in listOf("шт","кг") && (measure==null || measure==f.unit))
                measure=f.unit
            } else require(dim==role)
        }
        data[role]=f.n
    }
    val v=order.map { requireNotNull(data[it.toString()]) }
    val answer=if(stock) {
        val pool=v[0]+v[1]
        if (pool<v[2]) pool else pool-v[2]
    } else v[0]*v[1]
    val last=fields(parts.last()).singleOrNull() ?: return "?"
    require(lookup("end"+d,last.label)!=null)
    if (last.unit!=null) require(when(d) {
        "S" -> last.unit in listOf("кг","шт") && (measure==null || measure==last.unit)
        "B" -> last.unit=="руб"
        else -> last.unit=="км"
    })
    return v.joinToString(",")+"|"+answer+"|"+if(answer==last.n) "accept" else "conflict"
}

fun main() {
    generateSequence(::readLine).forEach {
        val (group,key,value)=it.split('\t')
        if (group=="case") {
            println(try { read(key,value) } catch (_:IllegalArgumentException) { "?" })
        } else dict.getOrPut(group) { mutableMapOf() }[key]=value
    }
}
