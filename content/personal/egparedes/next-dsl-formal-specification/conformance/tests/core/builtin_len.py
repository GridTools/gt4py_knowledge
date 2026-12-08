# entry: f
# expect: reject-type
# purepy: accept
# judgement: synth, rule: core-builtin
# status: current
def f(t: tuple[float, float]) -> int:
    return len(t)
print(f((1.0, 2.0)))
