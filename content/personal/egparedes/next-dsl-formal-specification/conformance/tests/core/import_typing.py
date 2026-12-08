# entry: f
# expect: reject-syntax
# purepy: accept
# judgement: syntax, rule: import
# status: current
from typing import Callable
def f(x: float) -> float:
    return x
print(f(1.0))
