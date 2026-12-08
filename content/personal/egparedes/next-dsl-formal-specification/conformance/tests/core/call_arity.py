# entry: f
# expect: reject-type
# judgement: synth, rule: call
# status: current
def g(x: float) -> float:
    return x
def f(x: float) -> float:
    return g(x, x)
