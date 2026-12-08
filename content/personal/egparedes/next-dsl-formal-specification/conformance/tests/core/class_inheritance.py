# entry: f
# expect: omitted
# purepy: accept
# judgement: omitted, rule: class-extend
# status: current
from dataclasses import dataclass

@dataclass
class P:
    x: float
@dataclass
class Q(P):
    y: float
def f(q: Q) -> float:
    return q.x + q.y
print(f(Q(1.0, 2.0)))
