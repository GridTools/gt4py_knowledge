# entry: f
# expect: reject-type
# judgement: stmt, rule: assign
# status: current
def f(x: float) -> float:
    y = x
    return y
