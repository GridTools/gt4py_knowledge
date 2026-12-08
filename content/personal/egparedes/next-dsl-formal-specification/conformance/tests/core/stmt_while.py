# entry: f
# expect: reject-syntax
# judgement: syntax, rule: stmt-while
# status: current
def f(x: float) -> float:
    while x > 0.0:
        return x
    return x
