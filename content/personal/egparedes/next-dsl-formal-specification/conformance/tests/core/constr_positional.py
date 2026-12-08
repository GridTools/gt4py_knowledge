# entry: f
# expect: accept
# judgement: synth, rule: constr
# status: current
from dataclasses import dataclass

@dataclass
class P:
    x: float
    c: bool
def f(x: float) -> P:
    return P(x, x > 0.0)
print(f(1.5).x)
print(f(1.5).c)
