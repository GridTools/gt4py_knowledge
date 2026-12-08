# entry: f
# expect: reject-type
# judgement: synth, rule: constr
# status: current
from dataclasses import dataclass

@dataclass
class P:
    x: float
def f(x: float) -> P:
    return P(x, x)
