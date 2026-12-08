# entry: f
# expect: reject-syntax
# judgement: syntax, rule: stmt-mutation
# status: current
from dataclasses import dataclass

@dataclass
class P:
    x: float
def f(p: P) -> float:
    p.x = 1.0
    return p.x
