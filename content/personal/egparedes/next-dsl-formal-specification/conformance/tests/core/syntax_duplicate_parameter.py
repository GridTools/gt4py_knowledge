# entry: f
# expect: reject-syntax
# judgement: syntax, rule: python-syntax
# status: current
def f(x: float, x: float) -> float:
    return x
