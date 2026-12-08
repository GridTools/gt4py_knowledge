# entry: f
# expect: reject-syntax
# judgement: syntax, rule: stmt-for
# status: current
def f(x: float, t: tuple[float, float]) -> float:
    for y in t:
        return y
    return x
