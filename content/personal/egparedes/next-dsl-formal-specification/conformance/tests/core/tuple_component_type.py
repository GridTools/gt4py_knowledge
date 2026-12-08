# entry: f
# expect: reject-type
# judgement: synth, rule: tuple
# status: current
def f(x: float, c: bool) -> tuple[float, float]:
    return (x, c)
