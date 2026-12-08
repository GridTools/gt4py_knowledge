# entry: f
# expect: reject-syntax
# purepy: accept
# judgement: syntax, rule: class-empty
# status: current
from dataclasses import dataclass
@dataclass
class P:
    pass
def f(x: float) -> float:
    return x
print(f(1.0))
