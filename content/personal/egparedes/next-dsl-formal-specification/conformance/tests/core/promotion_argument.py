# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-no-promotion
# status: current
def g(x: float) -> float:
    return x
def f(i: int) -> float:
    return g(i)
print(f(1))
