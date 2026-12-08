# entry: f
# expect: reject-syntax
# judgement: syntax, rule: expr-walrus
# status: current
def f(x: float) -> float:
    return (y := x)
