# entry: f
# expect: reject-type
# judgement: stmt, rule: assign
# status: current
def f(x: float, c: bool) -> float:
    y: float
    if c:
        y = x
    y = x
    return y
