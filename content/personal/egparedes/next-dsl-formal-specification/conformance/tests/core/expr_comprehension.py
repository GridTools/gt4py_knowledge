# entry: f
# expect: reject-syntax
# purepy: accept
# judgement: syntax, rule: expr-comprehension
# status: current
def f(x: float) -> float:
    return [y for y in [x]][0]
print(f(1.0))
