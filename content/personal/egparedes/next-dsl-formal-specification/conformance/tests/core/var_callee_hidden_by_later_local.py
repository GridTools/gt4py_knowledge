# entry: f
# expect: reject-type
# judgement: synth, rule: var
# status: current
def g(x: float) -> float:
    return x
def f(x: float) -> float:
    y: float = g(x)
    g: float = y
    return g
