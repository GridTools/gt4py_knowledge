# entry: f
# expect: omitted
# judgement: omitted, rule: unpacking-assignment
# status: current
def f(t: tuple[float, float]) -> float:
    a, b = t
    return a
