# entry: f
# expect: reject-syntax
# purepy: accept
# judgement: syntax, rule: module-item
# status: current
X: float
X = 2.0
def f(x: float) -> float:
    return x
print(f(1.0))
