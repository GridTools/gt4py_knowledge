# entry: f
# expect: reject-type
# judgement: synth, rule: core-first-order
# status: current
def g(x: float) -> float:
    return x
def f(x: float) -> float:
    return g
