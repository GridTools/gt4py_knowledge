# entry: f
# expect: reject-type
# judgement: stmt, rule: assign
# status: current
X = 1.0
def f(x: float) -> float:
    return x
