# entry: f
# expect: reject-syntax
# purepy: accept
# judgement: syntax, rule: module-item
# status: current
type F = float
def f(x: F) -> float:
    return x
print(f(1.0))
