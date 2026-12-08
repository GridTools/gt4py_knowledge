# entry: f
# expect: omitted
# judgement: omitted, rule: class-form
# status: current
from dataclasses import dataclass

@dataclass(frozen=True)
class P:
    x: float
def f(p: P) -> float:
    return p.x
