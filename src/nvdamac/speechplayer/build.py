"""Finds NV Speech Player's library, building it from the bundled C++ sources the first time if
the app or package did not ship one (needs a C++ compiler: xcode-select --install)."""
from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).parent
NAME = "libspeechPlayer.dylib" if sys.platform == "darwin" else "libspeechPlayer.so"
SOURCES = ("speechPlayer.cpp", "speechWaveGenerator.cpp", "frame.cpp")


def build(target: pathlib.Path) -> pathlib.Path:
    compiler = os.environ.get("CXX") or shutil.which("clang++") or shutil.which("c++") or shutil.which("g++")
    if not compiler:
        raise RuntimeError("NV Speech Player needs a C++ compiler to build: xcode-select --install")
    target.parent.mkdir(parents=True, exist_ok=True)
    flags = ["-O2", "-std=c++11", "-fPIC"]
    flags += ["-dynamiclib", "-arch", "arm64", "-arch", "x86_64"] if sys.platform == "darwin" else ["-shared"]
    subprocess.run([compiler, *flags, "-o", str(target), *(str(HERE / "native" / s) for s in SOURCES)],
                   check=True, capture_output=True)
    return target


def library_path() -> str:
    for candidate in (HERE / NAME,):
        if candidate.exists():
            return str(candidate)
    from .. import config
    cached = config.path().parent / "lib" / NAME
    sources = [HERE / "native" / s for s in SOURCES]
    if not cached.exists() or cached.stat().st_mtime < max(s.stat().st_mtime for s in sources):
        build(cached)
    return str(cached)


if __name__ == "__main__":          # python -m nvdamac.speechplayer.build: builds next to the package
    print(build(HERE / NAME))
