# entry: f
# expect: accept
# judgement: synth, rule: subscript-tuple
# status: current
def f(t: tuple[float, bool, int]) -> float:
    return t[0]
print(f((1.5, True, 3)))
