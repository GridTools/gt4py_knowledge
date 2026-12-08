# entry: f
# expect: accept
# judgement: synth, rule: constr
# status: current
from dataclasses import dataclass

@dataclass
class P:
    x: float
    y: float
def f(a: float) -> P:
    return P(y=a, x=a + a)
print(f(1.5).x)
print(f(1.5).y)
