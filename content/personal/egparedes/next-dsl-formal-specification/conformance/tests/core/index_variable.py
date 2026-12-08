# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-index-literal
# status: current
def f(t: tuple[float, float], i: int) -> float:
    return t[i]
print(f((1.0, 2.0), 1))
