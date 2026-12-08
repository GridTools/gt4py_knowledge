# entry: f
# expect: accept
# judgement: synth, rule: subscript-tuple-neg
# status: current
def f(t: tuple[float, bool, int]) -> tuple[int, float]:
    return (t[-1], t[-3])
print(f((1.5, True, 3)))
