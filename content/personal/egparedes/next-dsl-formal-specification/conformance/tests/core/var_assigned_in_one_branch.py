# entry: f
# expect: reject-type
# judgement: synth, rule: var
# status: current
def f(x: float, c: bool) -> float:
    y: float
    if c:
        y = x
    return y
