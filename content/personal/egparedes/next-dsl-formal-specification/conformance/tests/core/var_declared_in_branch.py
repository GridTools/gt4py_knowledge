# entry: f
# expect: reject-type
# judgement: synth, rule: var
# status: current
def f(x: float, c: bool) -> float:
    if c:
        y: float = x
    return y
