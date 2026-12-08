# entry: f
# expect: accept
# judgement: synth, rule: var
# status: current
def f(x: float) -> float:
    y: float = x * x
    z: float = y - x
    return z
print(f(1.5))
