# entry: f
# expect: reject-type
# judgement: stmt, rule: assign
# status: current
def f(c: bool) -> float:
    y: float
    y = c
    return y
