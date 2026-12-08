# entry: f
# expect: reject-type
# judgement: synth, rule: call
# status: current
def g(x: float, y: float) -> float:
    return x - y
def f(a: float) -> float:
    return g(y=a, x=1.0)
