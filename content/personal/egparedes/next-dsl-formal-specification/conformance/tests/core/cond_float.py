# entry: f
# expect: accept
# judgement: synth, rule: cond
# status: current
def f(c: bool, x: float, y: float) -> float:
    return x if c else y
print(f(True, 1.5, 2.5))
print(f(False, 1.5, 2.5))
