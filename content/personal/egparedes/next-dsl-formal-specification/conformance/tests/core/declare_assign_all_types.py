# entry: f
# expect: accept
# judgement: stmt, rule: declare-assign
# status: current
from dataclasses import dataclass

@dataclass
class P:
    x: float
def f(x: float, i: int) -> float:
    a: float = x
    b: int = i
    c: bool = x > a
    t: tuple[float, int] = (a, b)
    p: P = P(x)
    return p.x + t[0]
print(f(1.5, 2))
