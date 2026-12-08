# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-pow
# status: current
def f(i: int) -> float:
    return i ** -1
print(f(2))
