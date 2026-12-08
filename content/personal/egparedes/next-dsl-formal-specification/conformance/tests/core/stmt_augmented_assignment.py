# entry: f
# expect: reject-syntax
# judgement: syntax, rule: stmt-augassign
# status: current
def f(x: float) -> float:
    y: float = x
    y += 1.0
    return y
