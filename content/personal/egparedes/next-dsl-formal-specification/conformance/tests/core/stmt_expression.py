# entry: f
# expect: reject-syntax
# purepy: accept
# judgement: syntax, rule: stmt-expr
# status: current
def f(x: float) -> float:
    x + 1.0
    return x
print(f(0.5))
