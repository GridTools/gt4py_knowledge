"""Conformance runner for kind ``core``.

Usage::

    python -m gt4py_conformance [options]

Without options it runs the consistency check and the ``checker``, ``python``
and ``mypy`` adapters. The other adapters need the location of their tool::

    --purepy PATH         the `purepy` command of the pinned PurePy version
    --mypy PATH           a `mypy` command (default: the one on PATH)
    --gt4py-python PATH   a Python interpreter with gt4py installed
    --purepy-suite DIR    the `conformance-suite` directory of purepy-conformance;
                          checks that the reference checker accepts no program that
                          PurePy does not
"""

from __future__ import annotations

import argparse
import os
import pathlib
import sys

from . import adapters, checker, consistency, spec, testfile

HERE = pathlib.Path(__file__).resolve().parent.parent
CHAPTER = HERE.parent / "next-dsl-formal-specification_core.md"


def _expected_failures(name: str) -> dict[str, str]:
    path = HERE / "expected-failures" / f"{name}.txt"
    listed: dict[str, str] = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                test, _, reason = line.partition("|")
                listed[test.strip()] = reason.strip()
    return listed


def _purepy_suite(directory: pathlib.Path) -> tuple[list[str], str]:
    """The core must accept no program that PurePy does not accept."""
    problems, accepted, total = [], 0, 0
    for outcome_dir in sorted(p for p in directory.glob("*/*") if p.is_dir()):
        for case in sorted(outcome_dir.iterdir()):
            source = case / "main.py" if case.is_dir() else case
            if source.suffix != ".py" or not source.exists():
                continue
            total += 1
            if checker.check_source(source.read_text()).verdict == "accept":
                accepted += 1
                if outcome_dir.name not in ("agrees", "undefined"):
                    problems.append(f"accepts {outcome_dir.parent.name}/{outcome_dir.name}/{case.name}, which PurePy does not")
    return problems, f"{total} PurePy tests read, {accepted} are well-formed core programs"


def main() -> int:
    parser = argparse.ArgumentParser(prog="gt4py_conformance", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tests", type=pathlib.Path, default=HERE / "tests" / "core")
    parser.add_argument("--purepy")
    parser.add_argument("--mypy")
    parser.add_argument("--gt4py-python")
    parser.add_argument("--purepy-suite", type=pathlib.Path)
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    parser.add_argument("--write-chapter", action="store_true", help="regenerate the tables of the core chapter and exit")
    parser.add_argument("--verbose", action="store_true", help="list expected failures and unchecked tests")
    args = parser.parse_args()

    if args.write_chapter:
        spec.write(CHAPTER)
        return 0

    tests = testfile.load_all(args.tests)
    failed = False

    problems = consistency.check(tests, CHAPTER if CHAPTER.exists() else None)
    print(f"consistency: {len(tests)} tests, {len(problems)} problem(s)")
    for problem in problems:
        print(f"  {problem}")
    failed |= bool(problems)

    expected_output: dict[str, str] = {}
    for adapter in (
        adapters.CheckerAdapter(),
        adapters.PythonAdapter(),
        adapters.MypyAdapter(args.mypy),
        adapters.PurePyAdapter(args.purepy),
        adapters.Gt4pyFrontendAdapter(args.gt4py_python),
    ):
        reason = adapter.available()
        if reason:
            print(f"{adapter.name}: skipped, {reason}")
            continue
        outcomes = adapter.run(tests, args.jobs, expected_output)
        listed = _expected_failures(adapter.name)
        counts = {"pass": 0, "fail": 0, "expected failure": 0, "unchecked": 0}
        lines = []
        for test in tests:
            outcome = outcomes[test.name]
            status = outcome.status
            if test.name in listed:
                if status == "fail":
                    status = "expected failure"
                    if args.verbose:
                        lines.append(f"  expected failure {test.name}: {outcome.detail} [{listed[test.name]}]")
                else:
                    status = "fail"
                    lines.append(f"  FAIL {test.name}: listed as an expected failure, but the result is '{outcome.status}'")
            elif status == "fail":
                lines.append(f"  FAIL {test.name}: {outcome.detail}")
            counts[status] += 1
        for name in set(listed) - {test.name for test in tests}:
            counts["fail"] += 1
            lines.append(f"  FAIL {name}: listed as an expected failure, but there is no such test")
        summary = ", ".join(f"{count} {status}" for status, count in counts.items() if count)
        print(f"{adapter.name}: {summary}")
        print("\n".join(lines), end="\n" if lines else "")
        failed |= counts["fail"] > 0

    if args.purepy_suite:
        problems, summary = _purepy_suite(args.purepy_suite)
        print(f"purepy-suite: {summary}, {len(problems)} problem(s)")
        for problem in problems:
            print(f"  {problem}")
        failed |= bool(problems)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
