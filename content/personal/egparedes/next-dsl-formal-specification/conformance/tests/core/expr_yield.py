# entry: f
# expect: reject-syntax
# judgement: syntax, rule: expr-yield
# status: current
def f(x: float) -> float:
    y: float = yield x
    return y
