# entry: f
# expect: reject-type
# judgement: stmt, rule: return
# status: current
def f(x: float) -> tuple[float, float]:
    return (x, x, x)
