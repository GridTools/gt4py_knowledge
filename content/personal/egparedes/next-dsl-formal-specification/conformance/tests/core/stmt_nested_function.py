# entry: f
# expect: reject-syntax
# purepy: accept
# judgement: syntax, rule: stmt-nested-def
# status: current
def f(x: float) -> float:
    def g(y: float) -> float:
        return y
    return g(x)
print(f(1.0))
