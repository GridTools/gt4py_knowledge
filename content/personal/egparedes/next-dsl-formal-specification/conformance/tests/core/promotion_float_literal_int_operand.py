# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-no-promotion
# status: current
def f(i: int) -> float:
    return i + 1.0
print(f(1))
