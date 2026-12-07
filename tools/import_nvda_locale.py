#!/usr/bin/env python3
"""Imports NVDA's translations into this tree.

Scans src/nvdamac for the messages it speaks (_("..."), pgettext("ctx", "..."),
ngettext("one", "many", n)), looks each up in every NVDA nvda.po, and writes
src/nvdamac/locale/<lang>/messages.json; also copies each language's symbols.dic (punctuation and
symbol names) and characterDescriptions.dic (phonetic letters).

    python3 tools/import_nvda_locale.py /path/to/nvda   # a clone of github.com/nvaccess/nvda

Messages and their translations come from NVDA (GPL-2.0-or-later) unchanged, so NVDA's
translators' work carries over: anything we speak should use NVDA's own English message.
"""
import ast
import json
import pathlib
import re
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PKG = ROOT / "src" / "nvdamac"
OUT = PKG / "locale"


def used_messages():
    """(context, msgid, plural) of every translatable call in the package."""
    found = set()
    for path in PKG.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, (ast.Name, ast.Attribute)):
                continue
            name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr
            args = [a.value if isinstance(a, ast.Constant) and isinstance(a.value, str) else None for a in node.args]
            if name in ("check", "combo", "slider", "CheckBox", "Combo", "Slider", "Edit", "Button", "Item", "Sub",
                        "Panel") and args[:1] and args[0]:
                found.add(("", args[0], ""))          # labels of NVDA's menu and Settings dialog
            if name in ("_", "N_", "_label") and args[:1] and args[0]:
                found.add(("", args[0], ""))
            elif name == "pgettext" and len(args) >= 2 and args[0] and args[1]:
                found.add((args[0], args[1], ""))
            elif name == "ngettext" and len(args) >= 2 and args[0] and args[1]:
                found.add(("", args[0], args[1]))
    import json
    for table in json.loads((PKG / "braille_tables.json").read_text(encoding="utf-8"))["tables"]:
        found.add(("", table["name"], ""))          # braille table names, spoken in the settings
    control = json.loads((PKG / "control_types.json").read_text(encoding="utf-8"))
    for table in ("roleLabels", "stateLabels", "negativeStateLabels"):
        for ctx, msgid in control[table].values():   # controlTypes display strings, for add-ons
            found.add((ctx, msgid, ""))
    return found


def unquote(s):
    return ast.literal_eval(s) if s.startswith('"') else s


def parse_po(path):
    """{(ctx, msgid, plural): msgstr or [forms]} plus the Plural-Forms expression."""
    entries, cur, field, flags = {}, {}, None, ""

    def flush():
        if "msgid" in cur and "fuzzy" not in cur.get("flags", ""):
            key = (cur.get("msgctxt", ""), cur["msgid"], cur.get("msgid_plural", ""))
            if key[2]:
                forms = [cur[k] for k in sorted((k for k in cur if k.startswith("msgstr[")), key=lambda k: int(k[7:-1]))]
                if all(forms):
                    entries[key] = forms
            elif cur.get("msgstr"):
                entries[key] = cur["msgstr"]
        cur.clear()

    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line.startswith("#,"):
            flags = line
            continue
        if not line or line.startswith("#"):
            continue
        m = re.match(r'(msgctxt|msgid_plural|msgid|msgstr\[\d+\]|msgstr)\s+(".*")$', line)
        if m:
            field = m.group(1)
            starts_entry = field == "msgctxt" or (field == "msgid" and "msgid" in cur)
            if starts_entry and "msgid" in cur:
                flush()
            if starts_entry and flags:
                cur["flags"], flags = flags, ""
            cur[field] = unquote(m.group(2))
        elif line.startswith('"') and field:
            cur[field] += unquote(line)
    flush()
    header = entries.get(("", "", ""), "")
    plural = re.search(r"plural=([^;]+);?", header)
    return entries, plural.group(1).strip() if plural else "n != 1"


def main():
    nvda = pathlib.Path(sys.argv[1]) / "source" / "locale"
    wanted = used_messages()
    OUT.mkdir(parents=True, exist_ok=True)
    report = []
    for lang_dir in sorted(p for p in nvda.iterdir() if p.is_dir()):
        lang = lang_dir.name
        target = OUT / lang
        po = lang_dir / "LC_MESSAGES" / "nvda.po"
        messages, plural = {}, "n != 1"
        if po.exists():
            entries, plural = parse_po(po)
            for ctx, msgid, msgid_plural in wanted:
                value = entries.get((ctx, msgid, msgid_plural))
                if value:
                    key = (ctx + "\x04" if ctx else "") + msgid + ("\x00" + msgid_plural if msgid_plural else "")
                    messages[key] = value
        files = [f for f in ("symbols.dic", "characterDescriptions.dic") if (lang_dir / f).exists()]
        if not messages and not files:
            continue
        target.mkdir(exist_ok=True)
        for f in files:
            shutil.copyfile(lang_dir / f, target / f)
        (target / "messages.json").write_text(
            json.dumps({"plural": plural, "messages": messages}, ensure_ascii=False, sort_keys=True, indent=0),
            encoding="utf-8")
        report.append(f"{lang}: {len(messages)}/{len(wanted)} messages, {', '.join(files) or 'no dictionaries'}")
    print("\n".join(report))
    print(f"{len(wanted)} messages used")


if __name__ == "__main__":
    main()
