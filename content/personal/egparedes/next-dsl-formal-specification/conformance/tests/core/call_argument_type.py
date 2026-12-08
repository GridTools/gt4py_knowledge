# entry: f
# expect: reject-type
# judgement: synth, rule: call
# status: current
def g(x: float) -> float:
    return x
def f(c: bool) -> float:
    return g(c)
