# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-no-promotion
# status: current
def f(x: float) -> float:
    return x + (1 + 2)
print(f(1.5))
