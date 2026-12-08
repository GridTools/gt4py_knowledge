# entry: f
# expect: accept
# judgement: synth, rule: tuple
# status: current
def f(x: float, c: bool) -> tuple[float, bool, float]:
    return (x, c, -x)
print(f(1.5, True))
