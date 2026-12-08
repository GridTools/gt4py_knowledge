# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-no-promotion
# status: current
def f(i: int, x: float) -> tuple[float, float]:
    return (i, x)
print(f(1, 2.0))
