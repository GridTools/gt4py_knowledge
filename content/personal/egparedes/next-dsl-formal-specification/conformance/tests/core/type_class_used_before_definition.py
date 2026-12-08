# entry: f
# expect: reject-type
# judgement: resolve-type
# status: current
from dataclasses import dataclass

def f(p: P) -> float:
    return p.x
@dataclass
class P:
    x: float
print(f(P(1.5)))
