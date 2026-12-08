# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-order
# status: current
def f(a: float) -> float:
    return g(a)
def g(x: float) -> float:
    return x
print(f(2.0))
