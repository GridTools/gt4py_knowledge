# entry: f
# expect: reject-type
# judgement: stmt, rule: if
# status: current
def f(x: float) -> float:
    if x:
        return x
    return -x
