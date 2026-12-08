# entry: f
# expect: reject-type
# judgement: synth, rule: or
# status: current
def f(c: bool, x: float) -> bool:
    return x or c
