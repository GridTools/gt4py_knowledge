# entry: f
# expect: reject-syntax
# purepy: accept
# judgement: syntax, rule: expr-str
# status: current
def f(x: float) -> bool:
    return "a" == "b"
print(f(1.0))
