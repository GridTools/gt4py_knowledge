"""Replayable probes of the PurePy reference implementation for the formal-specification plan.

Each probe is a one-module program written to its own temporary directory, then
checked with ``purepy --check``, run with ``purepy`` and run with the current
Python interpreter. The ``purepy`` command comes from the wheel attached to the
releases of https://github.com/purepy-org/isabelle-purepy.

Usage::

    python purepy_probes.py [path-to-purepy]

The script prints one Markdown table row per probe and makes no assertions.
Each cell is the exit status followed by the last line of output.
"""

from __future__ import annotations

import pathlib
import subprocess
import sys
import tempfile

PROBES: list[tuple[str, str, str]] = [
    (
        "P01",
        "`and`, `or`, `not` on bools",
        """\
def f(a: bool, b: bool) -> bool:
    return a and not b or b
print(f(True, False))
""",
    ),
    (
        "P02",
        "Bare declaration, then one assignment per branch",
        """\
def f(x: float, c: bool) -> float:
    y: float
    if c:
        y = x
    else:
        y = -x
    return y
print(f(2.0, False))
""",
    ),
    (
        "P03",
        "`x + 1` with `x: int`",
        """\
def f(x: int) -> int:
    return x + 1
print(f(3))
""",
    ),
    (
        "P04",
        "`x + 1` with `x: float`",
        """\
def f(x: float) -> float:
    return x + 1
print(f(3.0))
""",
    ),
    (
        "P05",
        "`int / int` returning `float`",
        """\
def f(x: int, y: int) -> float:
    return x / y
print(f(-7, 2))
""",
    ),
    (
        "P06",
        "`int / int` returning `int`",
        """\
def f(x: int, y: int) -> int:
    return x / y
print(f(-7, 2))
""",
    ),
    (
        "P07",
        "`-7 // 2`",
        """\
def f(x: int, y: int) -> int:
    return x // y
print(f(-7, 2))
""",
    ),
    (
        "P08",
        "Float division by zero",
        """\
def f(x: float, y: float) -> float:
    return x / y
print(f(1.0, 0.0))
""",
    ),
    (
        "P09",
        "Plain function calling a plain function",
        """\
def helper(x: float) -> float:
    return x * 2.0
def f(x: float) -> float:
    return helper(x) + 1.0
print(f(1.0))
""",
    ),
    (
        "P10",
        "Module-level dataclass: construction and field access",
        """\
from dataclasses import dataclass
@dataclass
class P:
    x: float
    y: float
def f(p: P) -> float:
    return p.x + p.y
print(f(P(1.0, 2.0)))
""",
    ),
    (
        "P11",
        "Tuple parameter indexed with a literal",
        """\
def f(t: tuple[float, float]) -> float:
    return t[0] + t[1]
print(f((1.0, 2.0)))
""",
    ),
    (
        "P12",
        "Conditional expression with `not`",
        """\
def f(x: float, c: bool) -> float:
    return x if not c else x * 2.0
print(f(3.0, True))
""",
    ),
    (
        "P13",
        "`&` on bools",
        """\
def f(a: bool, b: bool) -> bool:
    return a & b
print(f(True, False))
""",
    ),
    (
        "P14",
        "`~` on a bool",
        """\
def f(a: bool) -> bool:
    return ~a
print(f(True))
""",
    ),
    (
        "P15",
        "Rebinding a declared name",
        """\
def f(x: float) -> float:
    y: float = x
    y = y * 2.0
    return y
print(f(1.0))
""",
    ),
    (
        "P16",
        "Unannotated local",
        """\
def f(x: float) -> float:
    y = x * 2.0
    return y
print(f(1.0))
""",
    ),
    (
        "P17",
        "Unpacking assignment",
        """\
def f(x: float) -> float:
    a, b = (x, x)
    return a + b
print(f(1.0))
""",
    ),
]


def _last_line(done: subprocess.CompletedProcess[str], path: str) -> str:
    text = done.stdout if done.stdout.strip() else done.stderr
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return lines[-1].replace(path + ":", "").strip().replace("|", "\\|") if lines else ""


def main() -> None:
    purepy = sys.argv[1] if len(sys.argv) > 1 else "purepy"
    for pid, claim, src in PROBES:
        with tempfile.TemporaryDirectory() as tmp:
            path = str(pathlib.Path(tmp) / "main.py")
            pathlib.Path(path).write_text(src)
            cells = [pid, claim]
            for cmd in ([purepy, "--check", path], [purepy, path], [sys.executable, path]):
                done = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
                cells.append(f"{done.returncode}: {_last_line(done, path)}")
        print("| " + " | ".join(cells) + " |", flush=True)


if __name__ == "__main__":
    main()
