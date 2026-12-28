"""Один раз с сетью сохранить закреплённые версии для windows_package.py --offline."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

import core_setup
import forge_setup as forge
import start
from windows_package import BOUNDARY, BOUNDARY_FILES


def download(target, url, expected):
    subprocess.run(["curl", "-q", "--proto", "=https", "--proto-redir", "=https",
                    "-fsSL", "--retry", "2", "--max-time", "600", "-o", target, url],
                   check=True, timeout=1860)
    if forge.digest(target) != expected:
        raise ValueError(f"Изменился {target.name}")


def freeze(target, windows):
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        inputs = Path(tmp) / "inputs"
        inputs.mkdir()
        for name, repo, revision, files, digest in (
                ("forge", forge.REPO, forge.REVISION, forge.SELECTED, forge.SOURCES),
                ("core", forge.REPO, core_setup.REVISION, core_setup.SELECTED, core_setup.SOURCES),
                ("sandbox", start.UPSTREAM, BOUNDARY,
                 ("LICENSE", "NOTICE", "prostranstvo/portable"), BOUNDARY_FILES)):
            # checkout на Windows оставляет временный checkout.git рядом с исходниками.
            work = Path(tmp) / name
            work.mkdir()
            source = work / "source"
            forge.checkout(source, revision, files, repo=repo)
            forge.verify_sources(source, digest)
            source.rename(inputs / name)
        core_setup.get_json(inputs / "json.jar")
        download(inputs / "compiler.zip", "https://github.com/JetBrains/kotlin/releases/download/"
                 f"v{forge.VERSION}/kotlin-compiler-{forge.VERSION}.zip", forge.KOTLIN_SHA)
        if windows:
            sys.path.insert(0, str(inputs / "sandbox/prostranstvo/portable"))
            sys.dont_write_bytecode = True
            import build_probe as probe
            import package
            cache = inputs / "native"
            cache.mkdir()
            for url, digest in ((package.URL, package.SHA256), probe.HEADERS, probe.ENGINE,
                                probe.CUDA, probe.CUBLAS):
                download(cache / digest, url, digest)
            forge.verify_sources(inputs / "sandbox", BOUNDARY_FILES)
        inputs.rename(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--windows", action="store_true", help="Добавить движок Windows x64 и CUDA")
    args = parser.parse_args()
    freeze(args.target.absolute(), args.windows)
