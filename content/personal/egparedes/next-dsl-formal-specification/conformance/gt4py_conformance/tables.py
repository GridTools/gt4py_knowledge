"""Access to ``core.toml``, the machine-readable source of the core chapter."""

from __future__ import annotations

import dataclasses
import functools
import pathlib
import tomllib

TABLE_FILE = pathlib.Path(__file__).resolve().parent.parent / "core.toml"

VERDICTS = ("accept", "reject-syntax", "reject-type", "undefined", "omitted")


@dataclasses.dataclass(frozen=True)
class Rule:
    id: str
    judgement: str
    origin: str  # "purepy" or "core"
    verdict: str  # verdict reported when the rule fails
    text: str
    tests: tuple[str, ...]
    unnamed: bool = False  # PurePy reports the judgement without a rule name
    no_purepy_accept_test: str = ""  # why a core rule has no test that PurePy accepts


@dataclasses.dataclass(frozen=True)
class Tables:
    meta: dict
    binops: dict[tuple[str, str, str], tuple[str, str]]  # (op, left, right) -> (result, status)
    unops: dict[tuple[str, str], tuple[str, str]]  # (op, operand) -> (result, status)
    rules: dict[str, Rule]
    syntax: dict[str, dict]
    raw: dict


@functools.cache
def load() -> Tables:
    raw = tomllib.loads(TABLE_FILE.read_text())
    binops = {
        (op, row["left"], row["right"]): (row["result"], row["status"])
        for row in raw["binop"]
        for op in row["ops"]
    }
    unops = {
        (op, row["operand"]): (row["result"], row["status"]) for row in raw["unop"] for op in row["ops"]
    }
    rules = {
        row["id"]: Rule(
            id=row["id"],
            judgement=row["judgement"],
            origin=row["origin"],
            verdict=row.get("verdict", "reject-type"),
            text=row["text"],
            tests=tuple(row["tests"]),
            unnamed=row.get("unnamed", False),
            no_purepy_accept_test=row.get("no_purepy_accept_test", ""),
        )
        for row in raw["rule"]
    }
    syntax = {row["id"]: row for row in raw["syntax"]}
    assert not set(rules) & set(syntax), "rule and syntax identifiers must be disjoint"
    return Tables(meta=raw["meta"], binops=binops, unops=unops, rules=rules, syntax=syntax, raw=raw)
