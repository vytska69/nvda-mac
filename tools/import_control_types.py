#!/usr/bin/env python3
"""Imports NVDA's controlTypes Role and State enums (names, values, spoken labels) into
src/nvdamac/control_types.json, for the controlTypes module add-ons import.

    python3 tools/import_control_types.py path/to/nvda
"""
import ast
import json
import pathlib
import sys

src = pathlib.Path(sys.argv[1]) / "source" / "controlTypes"
out = pathlib.Path(__file__).resolve().parent.parent / "src" / "nvdamac" / "control_types.json"


def enum(tree, cls):
    values = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == cls:
            for item in node.body:
                if isinstance(item, ast.Assign) and isinstance(item.targets[0], ast.Name) and item.targets[0].id.isupper():
                    v = item.value
                    if isinstance(v, ast.Constant):
                        values[item.targets[0].id] = v.value
                    elif isinstance(v, ast.Call) and getattr(v.func, "id", "") == "setBit":
                        values[item.targets[0].id] = 1 << v.args[0].value
    return values


def labels(tree, name):
    for node in ast.walk(tree):
        target = node.target if isinstance(node, ast.AnnAssign) else (node.targets[0] if isinstance(node, ast.Assign) else None)
        if getattr(target, "id", "") == name and isinstance(node.value, ast.Dict):
            result = {}
            for k, v in zip(node.value.keys, node.value.values):
                if isinstance(v, ast.Call) and v.args and isinstance(v.args[-1], ast.Constant):
                    ctx = v.args[0].value if getattr(v.func, "id", "") == "pgettext" else ""
                    result[k.attr] = [ctx, v.args[-1].value]
            return result
    return {}


role, state = (ast.parse((src / f).read_text(encoding="utf-8")) for f in ("role.py", "state.py"))
data = {"Role": enum(role, "Role"), "State": enum(state, "State"),
        "roleLabels": labels(role, "_roleLabels"), "stateLabels": labels(state, "_stateLabels"),
        "negativeStateLabels": labels(state, "_negativeStateLabels")}
out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print({k: len(v) for k, v in data.items()})
