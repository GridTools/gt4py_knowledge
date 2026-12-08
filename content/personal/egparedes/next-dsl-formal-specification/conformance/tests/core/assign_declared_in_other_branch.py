# entry: f
# expect: reject-type
# judgement: stmt, rule: assign
# status: current
def f(x: float, c: bool) -> float:
    if c:
        y: float = -x
    else:
        y = x
    return x
