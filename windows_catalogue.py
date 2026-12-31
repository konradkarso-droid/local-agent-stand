"""Build the finite catalogue from the pinned Forge checkout. No user input."""
import json
from pathlib import Path
import sys
import zipfile


sys.path.insert(0, str(Path(__file__).resolve().parent))
from construction.bindings import postfix, assemblies


def build(src, jar, *, compose=False):
    sys.path.insert(0, str(src / "tools/forge/desktop"))
    import program_build as forge
    classes, dispatcher = [], []
    with zipfile.ZipFile(jar, "a", compression=zipfile.ZIP_DEFLATED) as out:
        for size in (3, 4):
            catalogue = {}
            for tree in forge.rules(size):
                rule = postfix(tree)
                files = forge.launchers(size)
                for language in forge.LANGUAGES:
                    files.update({language + "/" + key: text for key, text
                                  in forge.sources(tree, size, language).items()})
                if rule in catalogue:
                    raise ValueError("duplicate rule")
                catalogue[rule] = files
                # Compile the exact two checked-in generator outputs in private namespaces.
                name = "Rule" + str(len(classes))
                body = files["kotlin/Parts.kt"] + files["kotlin/Calculation.kt"]
                classes.append(f"private object {name} {{\n{body}}}\n")
                args = ", ".join(f"x[{i}]" for i in range(size))
                dispatcher.append(f'    "{rule}" -> {name}.calculate({args})')
            out.writestr(f"calculators/{size}.json",
                         json.dumps(catalogue, ensure_ascii=False, sort_keys=True).encode())


    code = "package com.uroboros.calculator\n\n" + "\n".join(classes)
    entry = "internal fun compiledRule" if compose else "fun calculate"
    code += f"\n{entry}(id: String, x: List<Int>): Int = when (id) {{\n"
    code += "\n".join(dispatcher) + '\n    else -> error("unknown rule")\n}\n'
    if compose:
        code += ("\nfun calculate(id: String, x: List<Int>): Int =\n"
                 "    if (id.length == 2 * x.size + 1) Joined.calculate(id, x) else compiledRule(id, x)\n")
        (jar.parent / "compositions.tsv").write_text(assemblies(forge), encoding="ascii", newline="\n")
    (jar.parent / "CompiledRules.kt").write_text(code, encoding="utf-8")


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]), compose=True)
