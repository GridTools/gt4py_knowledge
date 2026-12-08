"""Generates the tables of the core chapter from ``core.toml``.

The chapter holds blocks delimited by ``<!-- generated: NAME -->`` and
``<!-- /generated -->``. :func:`write` replaces their content, and
:func:`stale_blocks` reports the blocks that no longer match the tables.
"""

from __future__ import annotations

import pathlib
import re

from . import tables

BLOCK = re.compile(r"(<!-- generated: ([\w-]+) -->\n)(.*?)(<!-- /generated -->)", re.DOTALL)


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _operators() -> str:
    raw = tables.load().raw
    lines = ["| Operators | Operand types | Result | Status |", "|---|---|---|---|"]
    for row in raw["binop"]:
        ops = ", ".join(f"`{op}`" for op in row["ops"])
        lines.append(f"| {ops} | `{row['left']}`, `{row['right']}` | `{row['result']}` | {row['status']} |")
    for row in raw["unop"]:
        ops = ", ".join(f"`{op}`" for op in row["ops"])
        lines.append(f"| unary {ops} | `{row['operand']}` | `{row['result']}` | {row['status']} |")
    return "\n".join(lines)


def _rules(origin: str, omitted: bool) -> str:
    """Typing rules of one origin, or (with ``omitted``) the type-level omitted features of any origin."""
    lines = ["| Rule | Judgement | Statement |", "|---|---|---|"]
    for rule in tables.load().rules.values():
        is_omitted = rule.verdict == "omitted"
        if is_omitted == omitted and (omitted or rule.origin == origin):
            name = f"`{rule.id}`" + (" (unnamed in PurePy)" if rule.unnamed else "")
            lines.append(f"| {name} | {rule.judgement} | {_cell(rule.text)} |")
    return "\n".join(lines)


def _syntax(verdict: str, purepy_accepts: bool) -> str:
    lines = ["| Identifier | Construct |", "|---|---|"]
    for ident, entry in tables.load().syntax.items():
        if entry["verdict"] == verdict and (entry["purepy"] == "accept") == purepy_accepts:
            lines.append(f"| `{ident}` | {_cell(entry['text'])} |")
    return "\n".join(lines)


def blocks() -> dict[str, str]:
    return {
        "operators": _operators(),
        "rules-purepy": _rules("purepy", omitted=False),
        "rules-core": _rules("core", omitted=False),
        "omitted-typing": _rules("core", omitted=True),
        "syntax-rejected-shared": _syntax("reject-syntax", purepy_accepts=False),
        "syntax-rejected-core": _syntax("reject-syntax", purepy_accepts=True),
        "syntax-omitted-shared": _syntax("omitted", purepy_accepts=False),
        "syntax-omitted-core": _syntax("omitted", purepy_accepts=True),
    }


def write(chapter: pathlib.Path) -> None:
    generated = blocks()
    text = BLOCK.sub(lambda m: m.group(1) + generated[m.group(2)] + "\n" + m.group(4), chapter.read_text())
    chapter.write_text(text)


def stale_blocks(chapter: pathlib.Path) -> list[str]:
    generated = blocks()
    found = {m.group(2): m.group(3).strip() for m in BLOCK.finditer(chapter.read_text())}
    problems = [f"{chapter.name}: generated block '{name}' is missing" for name in generated if name not in found]
    problems += [
        f"{chapter.name}: generated block '{name}' is out of date; run with --write-chapter"
        for name, content in found.items()
        if generated.get(name, "").strip() != content
    ]
    return problems
