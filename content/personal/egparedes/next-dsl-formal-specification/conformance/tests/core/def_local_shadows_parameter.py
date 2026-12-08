# entry: f
# expect: reject-type
# judgement: def-check, rule: def-body
# status: current
def f(x: float) -> float:
    x: float = 1.0
    return x
