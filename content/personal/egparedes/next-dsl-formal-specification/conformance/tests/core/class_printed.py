# entry: f
# expect: accept
# judgement: type-def, rule: class
# status: current
from dataclasses import dataclass

@dataclass
class P:
    x: float
    t: tuple[int, bool]
def f(x: float, i: int) -> P:
    return P(x, (i, True))
print(f(1.5, 2))
