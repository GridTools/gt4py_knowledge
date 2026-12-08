"""Adapters: each runs one implementation on the tests and judges the result.

An adapter returns, per test, an :class:`Outcome` whose ``status`` is

``pass``         the implementation did what the header requires;
``fail``         it did not;
``unchecked``    the header requires nothing of this implementation for this test.

The specification's claims that the adapters test:

* ``checker``         reports the header's verdict and attributes it to the header's rule.
* ``python``          runs every accepted program without error; its output is the expected output.
* ``mypy``            finds no error in an accepted program.
* ``purepy``          reports the header's PurePy verdict, attributes a shared rejection to
                      the same rule, and prints what Python prints for an accepted program.
* ``gt4py-frontend``  accepts every ``current`` accepted program as field operators, does not
                      yet accept a ``proposed`` one, and never crashes. gt4py has no mode for
                      kind ``core``, so it is not asked to reject what the core rejects.
"""

from __future__ import annotations

import concurrent.futures
import dataclasses
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

from . import checker, tables
from .testfile import Test


@dataclasses.dataclass(frozen=True)
class Outcome:
    status: str  # "pass" | "fail" | "unchecked"
    detail: str = ""


PASS = Outcome("pass")
UNCHECKED = Outcome("unchecked")


def _run(command: list[str], cwd: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, cwd=cwd, timeout=300)


def _last_line(process: subprocess.CompletedProcess[str]) -> str:
    lines = (process.stdout + process.stderr).strip().splitlines()
    return lines[-1][:200] if lines else ""


def _isolated(test: Test, action):
    """Run ``action(path)`` on a copy of the test alone in a fresh directory."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = pathlib.Path(tmp) / "main.py"
        shutil.copyfile(test.path, copy)
        return action(copy)


class Adapter:
    name = ""

    def available(self) -> str | None:
        """None when usable, otherwise the reason it is skipped."""
        return None

    def run(self, tests: list[Test], jobs: int, expected_output: dict[str, str]) -> dict[str, Outcome]:
        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
            outcomes = pool.map(lambda test: self.one(test, expected_output), tests)
            return {test.name: outcome for test, outcome in zip(tests, outcomes)}

    def one(self, test: Test, expected_output: dict[str, str]) -> Outcome:
        raise NotImplementedError


class CheckerAdapter(Adapter):
    name = "checker"

    def one(self, test: Test, expected_output: dict[str, str]) -> Outcome:
        result = checker.check_source(test.path.read_text())
        if result.verdict != test.check_verdict:
            return Outcome("fail", f"verdict {result.verdict}, expected {test.check_verdict}: {result}")
        diagnostic = result.diagnostic
        if diagnostic is not None and (diagnostic.judgement, diagnostic.rule) != (test.judgement, test.rule):
            return Outcome("fail", f"attributed to ({diagnostic.judgement}, {diagnostic.rule}), header says ({test.judgement}, {test.rule})")
        if diagnostic is None:  # the interface for one definition must agree on well-formed modules
            single = checker.check_definition(test.path.read_text(), test.entry)
            if single.verdict != "accept":
                return Outcome("fail", f"check_definition rejects the entry: {single}")
        return PASS


class PythonAdapter(Adapter):
    name = "python"

    def one(self, test: Test, expected_output: dict[str, str]) -> Outcome:
        if test.expect != "accept":
            return UNCHECKED
        process = _isolated(test, lambda path: _run([sys.executable, "-I", str(path)]))
        if process.returncode != 0:
            return Outcome("fail", f"exit status {process.returncode}: {_last_line(process)}")
        expected_output[test.name] = process.stdout
        return PASS


class MypyAdapter(Adapter):
    name = "mypy"

    def __init__(self, command: str | None) -> None:
        self.command = command or shutil.which("mypy")

    def available(self) -> str | None:
        return None if self.command else "no mypy command (pass --mypy)"

    def one(self, test: Test, expected_output: dict[str, str]) -> Outcome:
        if test.check_verdict != "accept":
            return UNCHECKED
        arguments = [self.command, "--config-file", os.devnull, "--no-error-summary", "--no-incremental"]
        process = _isolated(test, lambda path: _run([*arguments, str(path)], cwd=str(path.parent)))  # type: ignore[list-item]
        return PASS if process.returncode == 0 else Outcome("fail", _last_line(process))


class PurePyAdapter(Adapter):
    name = "purepy"
    verdicts = {0: "accept", 1: "reject-syntax", 3: "reject-type", 5: "omitted"}

    def __init__(self, command: str | None) -> None:
        self.command = command or shutil.which("purepy")

    def available(self) -> str | None:
        if not self.command:
            return "no purepy command (pass --purepy)"
        pinned = tables.load().meta["purepy"]
        version = self.version()
        if version is not None and version != pinned:
            return f"'{self.command}' is PurePy {version}, the specification pins {pinned}"
        return None

    def version(self) -> str | None:
        """The version of the installed distribution, or None when it cannot be found.

        The command has no ``--version`` option, so the interpreter named in its
        first line is asked for the version of the ``purepy`` distribution.
        """
        try:
            first = pathlib.Path(self.command).read_text().splitlines()[0]  # type: ignore[arg-type]
        except (OSError, UnicodeDecodeError, IndexError):
            return None
        if not first.startswith("#!"):
            return None
        query = "import importlib.metadata as m; print(m.version('purepy'))"
        try:
            process = _run([*first[2:].split(), "-c", query])
        except OSError:
            return None
        return process.stdout.strip() if process.returncode == 0 else None

    def one(self, test: Test, expected_output: dict[str, str]) -> Outcome:
        return _isolated(test, lambda path: self.judge(test, path, expected_output))

    def judge(self, test: Test, path: pathlib.Path, expected_output: dict[str, str]) -> Outcome:
        check = _run([self.command, "--check", str(path)])  # type: ignore[list-item]
        verdict = self.verdicts.get(check.returncode, f"exit status {check.returncode}")
        if verdict != test.purepy_check_verdict:
            return Outcome("fail", f"verdict {verdict}, expected {test.purepy_check_verdict}: {_last_line(check)}")
        rules = tables.load().rules
        shared = test.rule in rules and rules[test.rule].origin == "purepy" or test.rule is None
        if verdict == "reject-type" and test.expect == "reject-type" and shared:
            found = re.search(r"\[typing-rejects, rule ([\w-]+)", _last_line(check))
            given = found.group(1) if found else None
            if given != test.rule:
                return Outcome("fail", f"PurePy attributes the rejection to rule {given}, header says {test.rule}")
        if test.expect == "accept":
            run = _run([self.command, str(path)])  # type: ignore[list-item]
            if run.returncode != 0:
                return Outcome("fail", f"run exits with status {run.returncode}: {_last_line(run)}")
            if test.name in expected_output and run.stdout != expected_output[test.name]:
                return Outcome("fail", f"prints {run.stdout!r}, Python prints {expected_output[test.name]!r}")
        return PASS


class Gt4pyFrontendAdapter(Adapter):
    """Also compares every outcome with the recorded baseline, including tests it does not judge.

    The baseline file is the replayable evidence for what this chapter says the
    gt4py baseline accepts and rejects.
    """

    name = "gt4py-frontend"

    def __init__(self, python: str | None, baseline: pathlib.Path, write_baseline: bool = False) -> None:
        self.python = python
        self.baseline = baseline
        self.write_baseline = write_baseline

    def available(self) -> str | None:
        if not self.python:
            return "no interpreter with gt4py (pass --gt4py-python)"
        probe = _run([self.python, "-c", "import gt4py; print(gt4py.__version__)"])
        return None if probe.returncode == 0 else f"gt4py cannot be imported by '{self.python}'"

    def run(self, tests: list[Test], jobs: int, expected_output: dict[str, str]) -> dict[str, Outcome]:
        worker = pathlib.Path(__file__).with_name("gt4py_worker.py")
        process = _run([self.python, str(worker), *[str(test.path) for test in tests]])  # type: ignore[list-item]
        records = {}
        for line in process.stdout.splitlines():
            if line.startswith("{"):
                record = json.loads(line)
                records[record["test"]] = record
        if self.write_baseline:
            lines = [json.dumps(records[name], sort_keys=True) for name in sorted(records)]
            self.baseline.write_text("\n".join(lines) + "\n")
        recorded = {}
        if self.baseline.exists():
            for line in self.baseline.read_text().splitlines():
                recorded[json.loads(line)["test"]] = json.loads(line)["outcome"]
        outcomes = {}
        for test in tests:
            record = records.get(test.name)
            outcome = self.judge(test, record)
            before = recorded.get(test.name)
            if record is not None and before != record["outcome"]:
                outcome = Outcome("fail", f"outcome '{record['outcome']}' differs from the recorded baseline '{before}'")
            outcomes[test.name] = outcome
        return outcomes

    def judge(self, test: Test, record: dict | None) -> Outcome:
        if record is None:
            return Outcome("fail", "the worker produced no result")
        outcome, detail = record["outcome"], record.get("detail", "")
        if outcome == "crash":
            return Outcome("fail", f"crash: {detail}")
        if test.check_verdict != "accept":
            return UNCHECKED
        if test.status == "current":
            return PASS if outcome == "accept" else Outcome("fail", f"rejects a current test: {detail}")
        if outcome == "accept":
            return Outcome("fail", f"accepts a test marked proposed (needs {test.needs}); the status is stale")
        return PASS
