# entry: f
# expect: accept
# judgement: synth, rule: subscript-tuple
# status: current
def f(t: tuple[float, bool, int]) -> int:
    return t[2]
print(f((1.5, True, 3)))
