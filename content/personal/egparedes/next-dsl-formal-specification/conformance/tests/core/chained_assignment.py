# entry: f
# expect: omitted
# judgement: omitted, rule: chained-assignment
# status: current
def f(x: float) -> float:
    y: float
    z: float
    y = z = x
    return y
