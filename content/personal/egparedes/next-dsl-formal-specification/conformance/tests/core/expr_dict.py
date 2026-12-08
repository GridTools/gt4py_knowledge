# entry: f
# expect: reject-syntax
# purepy: accept
# judgement: syntax, rule: expr-dict
# status: current
def f(x: float) -> float:
    return {"a": x}["a"]
print(f(1.0))
