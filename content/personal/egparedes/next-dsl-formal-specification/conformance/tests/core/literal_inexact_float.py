# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-literal
# status: current
def f(x: float) -> bool:
    return x < 9007199254740993
print(f(9007199254740992.0))
