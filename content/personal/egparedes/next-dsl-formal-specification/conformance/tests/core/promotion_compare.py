# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-no-promotion
# status: current
def f(i: int, x: float) -> bool:
    return i == x
print(f(1, 1.0))
