# entry: f
# expect: reject-type
# judgement: stmt, rule: assign
# status: current
def f(x: float) -> float:
    x = 1.0
    return x
