# entry: f
# expect: reject-type
# judgement: synth, rule: cond
# status: current
def f(x: float) -> float:
    return x if x else -x
