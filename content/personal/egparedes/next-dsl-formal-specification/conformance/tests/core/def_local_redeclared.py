# entry: f
# expect: reject-type
# judgement: def-check, rule: def-body
# status: current
def f(x: float) -> float:
    y: float = x
    y: float = x + x
    return y
