# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-no-promotion
# status: current
def f() -> float:
    y: float = 1
    return y
print(f())
