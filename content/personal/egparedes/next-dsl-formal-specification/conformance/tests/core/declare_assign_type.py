# entry: f
# expect: reject-type
# judgement: stmt, rule: declare-assign
# status: current
def f(c: bool) -> float:
    y: float = c
    return y
