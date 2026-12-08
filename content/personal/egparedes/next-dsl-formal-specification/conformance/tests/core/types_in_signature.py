# entry: f
# expect: accept
# judgement: resolve-type
# status: current
from dataclasses import dataclass

@dataclass
class P:
    x: float
def f(a: bool, b: int, c: float, d: tuple[int, tuple[float, bool]], e: P) -> tuple[P, float]:
    return (e, d[1][0])
print(f(True, 1, 1.5, (2, (2.5, False)), P(3.5))[1])
