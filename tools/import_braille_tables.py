#!/usr/bin/env python3
"""Imports NVDA's list of braille tables (source/brailleTables/__tables.py) and the table renames
(RENAMED_TABLES) into src/nvdamac/braille_tables.json.

    python3 tools/import_braille_tables.py path/to/nvda
"""
import ast
import json
import pathlib
import sys

nvda = pathlib.Path(sys.argv[1])
out = pathlib.Path(__file__).resolve().parent.parent / "src" / "nvdamac" / "braille_tables.json"
tables = []
for node in ast.walk(ast.parse((nvda / "source/brailleTables/__tables.py").read_text(encoding="utf-8"))):
    if not (isinstance(node, ast.Call) and getattr(node.func, "id", "") == "addTable"):
        continue
    file_name = node.args[0].value
    name_node = node.args[1]
    name = name_node.args[0].value if isinstance(name_node, ast.Call) else name_node.value
    entry = {"file": file_name, "name": name, "contracted": False, "output": True, "input": True,
             "outputForLangs": [], "inputForLangs": []}
    for kw in node.keywords:
        value = ast.literal_eval(kw.value)
        entry[kw.arg] = sorted(value) if isinstance(value, (set, frozenset, list, tuple)) else value
    tables.append(entry)
init = ast.parse((nvda / "source/brailleTables/__init__.py").read_text(encoding="utf-8"))
renamed = {}
for node in ast.walk(init):
    if isinstance(node, (ast.Assign, ast.AnnAssign)):
        target = node.targets[0] if isinstance(node, ast.Assign) else node.target
        if getattr(target, "id", "") == "RENAMED_TABLES":
            renamed = ast.literal_eval(node.value)
out.write_text(json.dumps({"default": "en-ueb-g1.ctb", "tables": tables, "renamed": renamed},
                          ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(f"{len(tables)} tables, {len(renamed)} renames -> {out}")
