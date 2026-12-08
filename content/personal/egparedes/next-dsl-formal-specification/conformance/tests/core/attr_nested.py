# entry: f
# expect: accept
# judgement: synth, rule: attr-object
# status: current
from dataclasses import dataclass

@dataclass
class P:
    x: float
@dataclass
class Q:
    p: P
    t: tuple[float, bool]
def f(q: Q) -> float:
    return q.p.x + q.t[0]
print(f(Q(P(1.5), (2.0, True))))
