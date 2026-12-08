# entry: f
# expect: accept
# judgement: synth, rule: attr-object
# status: current
from dataclasses import dataclass

@dataclass
class P:
    x: float
    y: float
def f(p: P) -> float:
    return p.x - p.y
print(f(P(3.5, 1.0)))
