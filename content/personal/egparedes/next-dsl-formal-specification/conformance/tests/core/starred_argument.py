# entry: f
# expect: omitted
# judgement: omitted, rule: starred
# status: current
def g(x: float, y: float) -> float:
    return x
def f(t: tuple[float, float]) -> float:
    return g(*t)
