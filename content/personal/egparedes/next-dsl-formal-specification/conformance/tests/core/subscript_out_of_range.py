# entry: f
# expect: reject-type
# judgement: synth, rule: subscript-tuple
# status: current
def f(t: tuple[float, float]) -> float:
    return t[2]
