# entry: f
# expect: reject-syntax
# purepy: accept
# judgement: syntax, rule: expr-list
# status: current
def f(x: float) -> float:
    return [x][0]
print(f(1.0))
