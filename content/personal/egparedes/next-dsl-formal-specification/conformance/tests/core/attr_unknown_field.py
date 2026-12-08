# entry: f
# expect: reject-type
# judgement: synth, rule: attr-object
# status: current
from dataclasses import dataclass

@dataclass
class P:
    x: float
def f(p: P) -> float:
    return p.z
