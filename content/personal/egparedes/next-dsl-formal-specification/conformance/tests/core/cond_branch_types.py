# entry: f
# expect: reject-type
# judgement: synth, rule: cond
# status: current
def f(c: bool, x: float) -> float:
    return x if c else c
