# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-no-promotion
# status: current
def f(c: bool, i: int, x: float) -> float:
    return i if c else x
print(f(True, 1, 2.0))
