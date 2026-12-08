# entry: f
# expect: reject-type
# judgement: synth, rule: var
# status: current
from dataclasses import dataclass
def f(x: float) -> float:
    return P(x).x
@dataclass
class P:
    x: float
print(f(1.5))
