"""R149. У всех читателей на выходе полный и проверенный неизменяемый реестр."""
from functools import partial
import gc
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter

from construction.research.codec148 import package, read
from construction.research.measure139 import peak
from construction.research.measure148 import synthetic
from construction.research.reader149 import read_links


def compare(name, data):
    block, expected = package(data, "links")
    cases = {
        "R148": partial(read, block, expected),
        "buffer": partial(read_links, block, expected, by_row=False),
        "rows": partial(read_links, block, expected, by_row=True),
    }
    names = tuple(cases)
    times = {key: [] for key in names}
    for i in range(-1, 6):
        offset = i % len(names)
        for key in names[offset:] + names[:offset]:
            gc.collect()
            start = perf_counter()
            result = cases[key]()
            elapsed = (perf_counter() - start) * 1000
            if type(result) is not bytes or result != data:
                raise ValueError(("Не совпали байты", name, key))
            del result
            if i >= 0:
                times[key].append(elapsed)
    print(name, "storage_B", len(block) + len(expected), "returned_B", len(data))
    for key in names:
        extra = median(peak(cases[key]) for _ in range(3))
        print(key, "peak_B", extra, "ms", round(median(times[key]), 2), flush=True)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        original = Path(sys.argv[1]).read_bytes()
        if sha256(original).hexdigest() != "3ae3be049bf2452db187ffdf33e9c634677069f6f56b2c80f4123420bf869c4b":
            raise ValueError("Не тот реестр R134")
        compare("R134", original)
    for series, raw in synthetic():
        compare(series, raw)
