"""The header of a conformance test.

A test is one Python module that starts with comment lines of the form
``# key: value``::

    # entry: f
    # expect: reject-type
    # purepy: accept
    # judgement: synth, rule: core-no-promotion
    # status: current

``entry``      the definition under test.
``expect``     the verdict of the gt4py.next specification for kind ``core``.
``purepy``     the verdict of PurePy, when it differs from ``expect``.
``judgement``  the judgement, and usually the rule, the test exercises (an
               accepting test) or breaks (any other test).
``status``     ``current`` if the gt4py baseline accepts the constructs of an
               accepting test, ``proposed`` if it needs the extension or
               decision named by ``needs``.
"""

from __future__ import annotations

import dataclasses
import pathlib

from . import tables


@dataclasses.dataclass(frozen=True)
class Test:
    path: pathlib.Path
    entry: str
    expect: str
    purepy: str
    judgement: str
    rule: str | None
    status: str
    needs: str | None

    @property
    def name(self) -> str:
        return self.path.stem

    @property
    def check_verdict(self) -> str:
        """The verdict of the check step: ``undefined`` is only visible when running."""
        return "accept" if self.expect == "undefined" else self.expect

    @property
    def purepy_check_verdict(self) -> str:
        return "accept" if self.purepy == "undefined" else self.purepy


class HeaderError(ValueError):
    pass


def load(path: pathlib.Path) -> Test:
    fields: dict[str, str] = {}
    for line in path.read_text().splitlines():
        if not line.startswith("# ") or ":" not in line:
            break
        key, _, value = line[2:].partition(":")
        fields[key.strip()] = value.strip()
    missing = {"entry", "expect", "judgement"} - set(fields)
    if missing:
        raise HeaderError(f"{path.name}: missing header field(s) {sorted(missing)}")
    judgement, _, rest = fields["judgement"].partition(",")
    rule = rest.partition(":")[2].strip() or None
    test = Test(
        path=path,
        entry=fields["entry"],
        expect=fields["expect"],
        purepy=fields.get("purepy", fields["expect"]),
        judgement=judgement.strip(),
        rule=rule,
        status=fields.get("status", "current"),
        needs=fields.get("needs"),
    )
    for verdict in (test.expect, test.purepy):
        if verdict not in tables.VERDICTS:
            raise HeaderError(f"{path.name}: unknown verdict '{verdict}'")
    if test.status not in ("current", "proposed"):
        raise HeaderError(f"{path.name}: unknown status '{test.status}'")
    return test


def load_all(directory: pathlib.Path) -> list[Test]:
    return [load(path) for path in sorted(directory.glob("*.py"))]
