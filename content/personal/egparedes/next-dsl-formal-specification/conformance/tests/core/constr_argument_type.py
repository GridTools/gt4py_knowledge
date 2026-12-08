# entry: f
# expect: reject-type
# judgement: synth, rule: constr
# status: current
from dataclasses import dataclass

@dataclass
class P:
    x: float
def f(c: bool) -> P:
    return P(c)
