# entry: f
# expect: reject-type
# judgement: module, rule: module
# status: current
from dataclasses import dataclass
from dataclasses import dataclass
@dataclass
class P:
    x: float
def f(p: P) -> float:
    return p.x
