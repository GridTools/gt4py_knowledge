# entry: f
# expect: omitted
# judgement: omitted, rule: slicing
# status: current
def f(t: tuple[float, float, float]) -> tuple[float, float]:
    return t[0:2]
