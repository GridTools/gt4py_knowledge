# entry: f
# expect: reject-type
# judgement: synth, rule: and
# status: current
def f(c: bool, x: float) -> bool:
    return c and x
