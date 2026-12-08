# entry: f
# expect: reject-type
# judgement: type-def, rule: class
# status: current
from dataclasses import dataclass
@dataclass
class P:
    x: float
    x: float
def f(p: P) -> float:
    return p.x
