# entry: f
# expect: omitted
# judgement: omitted, rule: class-form
# status: current
from dataclasses import dataclass

@dataclass
class P:
    x: float = 1.0
def f(p: P) -> float:
    return p.x
