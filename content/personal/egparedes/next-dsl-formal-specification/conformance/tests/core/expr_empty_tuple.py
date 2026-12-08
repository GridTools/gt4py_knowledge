# entry: f
# expect: reject-syntax
# purepy: accept
# judgement: syntax, rule: expr-empty-tuple
# status: current
def f(x: float) -> bool:
    return () == ()
print(f(1.0))
