# entry: f
# expect: reject-syntax
# judgement: syntax, rule: import-star
# status: current
from dataclasses import *
def f(x: float) -> float:
    return x
