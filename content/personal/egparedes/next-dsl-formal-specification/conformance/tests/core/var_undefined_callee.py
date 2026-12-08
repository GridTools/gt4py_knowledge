# entry: f
# expect: reject-type
# judgement: synth, rule: var
# status: current
def f(x: float) -> float:
    return g(x)
