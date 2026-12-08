# entry: f
# expect: reject-syntax
# judgement: syntax, rule: stmt-global
# status: current
def f(x: float) -> float:
    global y
    return x
