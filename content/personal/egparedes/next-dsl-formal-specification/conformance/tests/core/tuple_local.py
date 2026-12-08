# entry: f
# expect: accept
# judgement: synth, rule: tuple
# status: current
def f(x: float, y: float) -> float:
    t: tuple[float, float] = (x + y, x - y)
    return t[0] * t[1]
print(f(3.0, 1.5))
