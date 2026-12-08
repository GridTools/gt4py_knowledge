# entry: f
# expect: reject-syntax
# purepy: accept
# judgement: syntax, rule: expr-lambda
# status: current
def f(x: float) -> float:
    return (lambda y: y)(x)
print(f(1.0))
