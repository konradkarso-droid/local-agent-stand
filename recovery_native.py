"""Дочерний процесс для сборки локального движка из проверенных исходников."""
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import recovery
    from windows_package import BOUNDARY_FILES
    source, cache, image = map(Path, sys.argv[1:])
    recovery.forge.verify_sources(source, BOUNDARY_FILES)
    recovery.native(source, cache, image)
