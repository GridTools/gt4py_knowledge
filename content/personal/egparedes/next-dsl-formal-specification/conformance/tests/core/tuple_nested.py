# entry: f
# expect: accept
# judgement: synth, rule: tuple
# status: current
def f(x: float) -> tuple[tuple[float, bool], float]:
    return ((x, x > 0.0), x)
print(f(1.5))
