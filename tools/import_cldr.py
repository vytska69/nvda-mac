#!/usr/bin/env python3
"""Builds locale/<lang>/cldr.dic (emoji and Unicode symbol names) as NVDA's nvda-cldr does.

    python3 tools/import_cldr.py /path/to/nvda-cldr /path/to/cldr

nvda-cldr (github.com/nvaccess/nvda-cldr) maps NVDA's locales to CLDR's; CLDR's
common/annotations and common/annotationsDerived (github.com/unicode-org/cldr, a sparse clone is
enough) hold the names. English names get level "none", so emoji are read even with punctuation
off; other languages inherit that level, as in NVDA.
"""
import importlib.util
import pathlib
import sys
from collections import OrderedDict
from xml.etree import ElementTree

OUT = pathlib.Path(__file__).resolve().parent.parent / "src" / "nvdamac" / "locale"


def main():
    nvda_cldr, cldr = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    spec = importlib.util.spec_from_file_location("nvda_cldr_build", nvda_cldr / "build.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    common = next(p for p in (cldr / "common", cldr / "production" / "common") if (p / "annotations").is_dir())
    for nvda_locale, cldr_locales in build.getNvdaToCldrLocales().items():
        sources = [common / "annotations" / f"{c}.xml" for c in cldr_locales] + \
                  [common / "annotationsDerived" / f"{c}.xml" for c in cldr_locales]
        names = OrderedDict()
        for source in sources:
            if not source.exists():
                continue
            for element in ElementTree.parse(source).iter("annotation"):
                if element.attrib.get("type") == "tts" and element.text:
                    names[element.attrib["cp"]] = element.text.replace(":", "")
        if not names:
            continue
        level = "none" if nvda_locale == "en" else "-"
        existing = {p.name.lower(): p.name for p in OUT.iterdir() if p.is_dir()} if OUT.is_dir() else {}
        target = OUT / existing.get(nvda_locale.lower(), nvda_locale)
        target.mkdir(parents=True, exist_ok=True)
        with open(target / "cldr.dic", "w", encoding="utf-8") as f:
            f.write("symbols:\n")
            for cp, name in names.items():
                cp = cp.replace("\\", "\\\\").replace("#", "\\#").replace("\t", "\\t")
                f.write(f"{cp}\t{name}\t{level}\n")
        print(f"{nvda_locale}: {len(names)} names")


if __name__ == "__main__":
    main()
