# entry: f
# expect: accept
# judgement: type-def, rule: class
# status: current
from dataclasses import dataclass

@dataclass
class P:
    x: float
    i: int
    c: bool
    t: tuple[float, float]
def f(p: P) -> bool:
    return p.c
print(f(P(1.5, 2, True, (1.0, 2.0))))
