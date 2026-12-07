"""Math, spoken: MathML in web pages (Safari and Chrome expose it to the accessibility API as AXMath*
subroles) read as words, as NVDA reads math with MathCAT: "x squared plus 1", "fraction, a over b,
end fraction", "the square root of 2". In browse mode a formula is one line; Enter on it opens the
formula part by part (numerator, denominator, base, exponent...) to read with the arrows.
"""
from __future__ import annotations

from typing import Any

from .i18n import _

MATH_ROOT = ("AXDocumentMath", "AXMath")

OPERATORS = {
    "=": "equals", "+": "plus", "-": "minus", "−": "minus", "×": "times", "⋅": "times", "·": "times",
    "*": "times", "/": "divided by", "÷": "divided by", "±": "plus or minus", "∓": "minus or plus",
    "<": "is less than", ">": "is greater than", "≤": "is less than or equal to",
    "≥": "is greater than or equal to", "≠": "is not equal to", "≈": "is approximately equal to",
    "∑": "the sum", "∏": "the product", "∫": "the integral", "∞": "infinity", "→": "approaches",
    "∈": "is an element of", "∉": "is not an element of", "⊂": "is a subset of", "∪": "union",
    "∩": "intersection", "′": "prime", "!": "factorial", "%": "percent", "∂": "partial", "∇": "del",
    "(": "open paren", ")": "close paren", "[": "open bracket", "]": "close bracket",
    "{": "open brace", "}": "close brace", "|": "vertical bar", ",": "comma",
}
LETTERS = {"π": "pi", "θ": "theta", "α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "Δ": "cap delta",
           "λ": "lambda", "μ": "mu", "σ": "sigma", "Σ": "cap sigma", "φ": "phi", "ω": "omega", "Ω": "cap omega",
           "ε": "epsilon", "ρ": "rho", "τ": "tau"}
ORDINALS = {"2": "square", "3": "cube", "4": "fourth", "5": "fifth", "6": "sixth", "7": "seventh",
            "8": "eighth", "9": "ninth", "10": "tenth", "n": "nth"}


def is_math(node: Any) -> bool:
    return node.subrole in MATH_ROOT or str(node.get("AXRoleDescription") or "").lower() == "math"


def _children(node: Any) -> list:
    return list(node.get("AXChildren") or [])


def _leaf_text(node: Any) -> str:
    value = node.get("AXValue")
    if not isinstance(value, str) or not value:
        value = node.get("AXTitle") or node.get("AXDescription") or ""
    if not value:
        value = "".join(_leaf_text(c) for c in _children(node))
    return str(value).strip()


def _is_simple(node: Any) -> bool:
    return node.subrole in ("AXMathIdentifier", "AXMathNumber", "AXMathText") or \
        (not _children(node) and len(_leaf_text(node)) <= 3)


def _part(node: Any, attribute: str, index: int):
    value = node.get(attribute)
    if isinstance(value, list):
        value = value[0] if value else None
    if value is None:
        kids = _children(node)
        value = kids[index] if len(kids) > index else None
    return value


def speak(node: Any) -> str:
    """Words for a math element and everything in it."""
    if node is None:
        return ""
    sub = node.subrole
    if sub == "AXMathFraction":
        num, den = _part(node, "AXMathFractionNumerator", 0), _part(node, "AXMathFractionDenominator", 1)
        if _is_simple(num) and _is_simple(den):
            return f"{speak(num)} {_('over')} {speak(den)}"
        return f"{_('fraction')}, {speak(num)} {_('over')} {speak(den)}, {_('end fraction')}"
    if sub == "AXMathSquareRoot":
        radicand = _part(node, "AXMathRootRadicand", 0) if node.get("AXMathRootRadicand") else None
        inside = [radicand] if radicand is not None else _children(node)
        body = " ".join(speak(c) for c in inside)
        simple = len(inside) == 1 and _is_simple(inside[0])
        return f"{_('the square root of')} {body}" + ("" if simple else f", {_('end root')}")
    if sub == "AXMathRoot":
        radicand, index = _part(node, "AXMathRootRadicand", 0), _part(node, "AXMathRootIndex", 1)
        n = _leaf_text(index) if index is not None else ""
        name = ORDINALS.get(n, f"{speak(index)}th")
        return f"{_('the')} {_(name)} {_('root of')} {speak(radicand)}, {_('end root')}"
    if sub in ("AXMathSubscriptSuperscript", "AXMathSuperscript", "AXMathSubscript"):
        base = _part(node, "AXMathBase", 0)
        sup = node.get("AXMathSuperscript")
        subs = node.get("AXMathSubscript")
        kids = _children(node)
        if sup is None and subs is None:
            if sub == "AXMathSuperscript" and len(kids) > 1:
                sup = kids[1]
            elif sub == "AXMathSubscript" and len(kids) > 1:
                subs = kids[1]
            elif len(kids) > 2:
                subs, sup = kids[1], kids[2]
        sup = sup[0] if isinstance(sup, list) else sup
        subs = subs[0] if isinstance(subs, list) else subs
        out = speak(base)
        if subs is not None:
            out += f" {_('sub')} {speak(subs)}"
        if sup is not None:
            power = _leaf_text(sup)
            if power == "2":
                out += f" {_('squared')}"
            elif power == "3":
                out += f" {_('cubed')}"
            elif _is_simple(sup):
                out += f" {_('to the')} {speak(sup)} {_('power')}"
            else:
                out += f" {_('raised to the')} {speak(sup)} {_('power')}"
        return out
    if sub == "AXMathUnderOver":
        base = _part(node, "AXMathBase", 0)
        under, over = node.get("AXMathUnderscript"), node.get("AXMathOverscript")
        under = under[0] if isinstance(under, list) else under
        over = over[0] if isinstance(over, list) else over
        out = speak(base)
        if under is not None:
            out += f" {_('from')} {speak(under)}"
        if over is not None:
            out += f" {_('to')} {speak(over)}"
        return out
    if sub == "AXMathFenced":
        opening = node.get("AXMathFencedOpen") or "("
        closing = node.get("AXMathFencedClose") or ")"
        inner = " ".join(speak(c) for c in _children(node))
        return f"{_(OPERATORS.get(opening, opening))} {inner} {_(OPERATORS.get(closing, closing))}"
    if sub == "AXMathOperator":
        op = _leaf_text(node)
        return _(OPERATORS[op]) if op in OPERATORS else op
    if sub in ("AXMathIdentifier", "AXMathNumber", "AXMathText") or not _children(node):
        text = _leaf_text(node)
        if text in OPERATORS:
            return _(OPERATORS[text])
        return " ".join(_(LETTERS[c]) if c in LETTERS else c for c in text) if any(c in LETTERS for c in text) else text
    if sub == "AXMathTable":
        rows = []
        for i, row in enumerate(_children(node), 1):
            cells = [speak(c) for c in _children(row)]
            rows.append(f"{_('row')} {i}: " + ", ".join(cells))
        return f"{_('matrix')} " + "; ".join(rows) + f", {_('end matrix')}"
    return " ".join(t for t in (speak(c) for c in _children(node)) if t)


def parts(node: Any, depth: int = 0) -> list[str]:
    """The formula part by part, indented by depth, for reading it a piece at a time."""
    lines = [("  " * depth) + speak(node)]
    if node.subrole in ("AXMathIdentifier", "AXMathNumber", "AXMathOperator", "AXMathText"):
        return lines
    for child in _children(node):
        if child.subrole and child.subrole.startswith("AXMath"):
            lines += parts(child, depth + 1)
    return lines
