# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-literal
# status: current
def f(i: int) -> bool:
    return i < 9223372036854775808
print(f(1))
