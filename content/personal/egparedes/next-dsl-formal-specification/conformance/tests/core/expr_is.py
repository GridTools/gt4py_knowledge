# entry: f
# expect: reject-syntax
# judgement: syntax, rule: expr-is
# status: current
def f(x: float) -> bool:
    return x is x
