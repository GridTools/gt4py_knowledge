# entry: f
# expect: reject-syntax
# purepy: accept
# judgement: syntax, rule: expr-none
# status: current
def f(x: float) -> bool:
    return None == None
print(f(1.0))
