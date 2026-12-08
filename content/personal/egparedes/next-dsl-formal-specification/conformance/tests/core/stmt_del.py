# entry: f
# expect: reject-syntax
# judgement: syntax, rule: stmt-del
# status: current
def f(x: float) -> float:
    del x
    return 1.0
