"""Checks that the tables, the tests and the chapter stay in step. No implementation is run."""

from __future__ import annotations

import pathlib

from . import spec, tables
from .testfile import Test

REJECTIONS = ("reject-syntax", "reject-type", "omitted")


def check(tests: list[Test], chapter: pathlib.Path | None) -> list[str]:
    tab = tables.load()
    problems: list[str] = []
    accepting: dict[str, int] = {}
    rejecting: dict[str, int] = {}
    purepy_accepts: dict[str, int] = {}

    for test in tests:
        ident = test.rule
        if ident is None:  # the header names a judgement only: find the unnamed rule it stands for
            unnamed = [r.id for r in tab.rules.values() if r.unnamed and r.judgement == test.judgement]
            if len(unnamed) != 1:
                problems.append(f"{test.name}: header names no rule")
                continue
            ident = unnamed[0]
        if ident in tab.rules:
            rule = tab.rules[ident]
            judgement, verdict = rule.judgement, rule.verdict
        elif ident in tab.syntax:
            verdict = tab.syntax[ident]["verdict"]
            judgement = "omitted" if verdict == "omitted" else "syntax"
        else:
            problems.append(f"{test.name}: unknown rule '{ident}'")
            continue
        if judgement != test.judgement:
            problems.append(f"{test.name}: rule '{ident}' belongs to judgement '{judgement}', header says '{test.judgement}'")
        if test.check_verdict == "accept":
            accepting[ident] = accepting.get(ident, 0) + 1
            if ident in tab.syntax:
                problems.append(f"{test.name}: an accepting test cannot exercise excluded construct '{ident}'")
        else:
            rejecting[ident] = rejecting.get(ident, 0) + 1
            if test.expect != verdict:
                problems.append(f"{test.name}: rule '{ident}' gives verdict '{verdict}', header expects '{test.expect}'")
            if test.purepy_check_verdict == "accept":
                purepy_accepts[ident] = purepy_accepts.get(ident, 0) + 1
        if test.expect in REJECTIONS and test.purepy in REJECTIONS and test.expect != test.purepy:
            problems.append(f"{test.name}: where PurePy rejects, the core copies its verdict ({test.purepy}), header expects {test.expect}")
        if test.expect in ("accept", "undefined") and test.purepy_check_verdict != "accept":
            problems.append(f"{test.name}: a well-formed core program must be well-formed PurePy")
        if test.status == "proposed" and not test.needs:
            problems.append(f"{test.name}: status 'proposed' needs a 'needs' field")
        if test.status == "proposed" and test.check_verdict != "accept":
            problems.append(f"{test.name}: only accepting tests can be 'proposed'")

    for rule in tab.rules.values():
        if "accept" in rule.tests and not accepting.get(rule.id):
            problems.append(f"rule '{rule.id}' has no accepting test")
        if "reject" in rule.tests and not rejecting.get(rule.id):
            problems.append(f"rule '{rule.id}' has no rejecting test")
        restricts = rule.origin == "core" and not rule.no_purepy_accept_test
        if restricts and "reject" in rule.tests and not purepy_accepts.get(rule.id):
            problems.append(f"core restriction '{rule.id}' has no test that PurePy accepts")
    for ident, entry in tab.syntax.items():
        if not rejecting.get(ident):
            problems.append(f"excluded construct '{ident}' has no test")
        if entry["purepy"] == "accept" and not purepy_accepts.get(ident):
            problems.append(f"excluded construct '{ident}' is valid PurePy but has no test that PurePy accepts")
        if entry["purepy"] != "accept" and entry["purepy"] != entry["verdict"]:
            problems.append(f"excluded construct '{ident}': verdict differs from PurePy's")

    if chapter is not None:
        problems.extend(spec.stale_blocks(chapter))
    return problems
