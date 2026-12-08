# entry: f
# expect: reject-syntax
# purepy: accept
# judgement: syntax, rule: expr-in
# status: current
def f(x: float, t: tuple[float, float]) -> bool:
    return x in t
print(f(1.0, (1.0, 2.0)))
