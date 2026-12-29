"""Build the standalone product once. No compiler on the owner's machine."""
import os
from pathlib import Path
import shutil
import struct
import subprocess
import zipfile

import start

WINDOW_SOURCES = ("OfflineCalculator.kt", "CalculationHistory.kt")


def icon(path):
    # Original calculator glyph. 32-bit BGRA DIB, size 64 with an AND mask.
    size = 64
    pixels, mask = bytearray(), bytearray()
    for y in reversed(range(size)):
        row = 0
        for x in range(size):
            dx, dy = max(0, abs(x - 31.5) - 13), max(0, abs(y - 31.5) - 20)
            color = 0x125B56 if dx*dx + dy*dy < 100 else None
            if 16 <= x < 48 and 10 <= y < 24:
                color = 0xE2F8EE
            if 16 <= x < 48 and 29 <= y < 54 and (x-16) % 12 < 8 and (y-29) % 10 < 6:
                color = 0xFFBB55 if x >= 40 else 0xFFFFFF
            row = (row << 1) | int(color is None)
            pixels.extend(struct.pack("<I", 0 if color is None else color | 0xFF000000))
        mask.extend(row.to_bytes(8, "big"))
    image = struct.pack("<IiiHHIIiiII", 40, size, size*2, 1, 32, 0, len(pixels), 0, 0, 0, 0) + pixels + mask
    path.write_bytes(struct.pack("<HHHBBBBHHII", 0, 1, 1, size, size, 0, 0, 1, 32, len(image), 22) + image)


def compile_product(root, kotlin, env):
    product = root / "product"
    product.mkdir()
    jar = product / "product.jar"
    home = str(kotlin)
    subprocess.run(["java", "-Xmx1g", "-Dfile.encoding=UTF-8", "-cp", str(kotlin / "lib/*"),
                    "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler", "-kotlin-home", home,
                    "-d", jar, root / "CompiledRules.kt", *(start.ROOT / name for name in WINDOW_SOURCES)],
                   check=True, env=env, timeout=240)
    shutil.copyfile(kotlin / "lib/kotlin-stdlib.jar", product / "kotlin-stdlib.jar")
    return jar


def bundle(root, jar, kotlin, env):
    flags = []
    if os.name == "nt":
        glyph = root / "calculator.ico"
        icon(glyph)
        flags = ["--icon", glyph]
    subprocess.run(["jpackage", "--type", "app-image", "--name", "Calculator",
                    "--input", root / "product", "--dest", root / "export",
                    "--main-jar", "product.jar", "--main-class", "com.uroboros.calculator.OfflineCalculatorKt",
                    "--add-modules", "java.desktop,jdk.charsets", "--java-options", "-Dfile.encoding=UTF-8",
                    "--java-options", "-Xmx128m", *flags], env=env, check=True, timeout=180)
    image = root / "export/Calculator"
    shutil.copytree(kotlin / "license", image / "kotlin-license")
    for name in ("LICENSE", "NOTICE"):
        shutil.copyfile(start.ROOT / name, image / name)
    # This is a fixed, bundled image. The calculator descriptor is added only after verification.
    template = root / "product.zip"
    with zipfile.ZipFile(template, "w", compression=zipfile.ZIP_DEFLATED) as out:
        for path in sorted(image.rglob("*")):
            if path.is_file():
                out.write(path, path.relative_to(image).as_posix())
    with zipfile.ZipFile(jar, "a") as out:
        out.write(template, "product.zip")
        for name in WINDOW_SOURCES:
            out.write(start.ROOT / name, name)
