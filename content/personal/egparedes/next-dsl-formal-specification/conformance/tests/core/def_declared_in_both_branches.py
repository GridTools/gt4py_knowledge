# entry: f
# expect: reject-type
# judgement: def-check, rule: def-body
# status: current
def f(x: float) -> float:
    if x < 0.0:
        y: float = -x
        return y
    else:
        y: float = x
        return y
