# entry: f
# expect: accept
# judgement: synth, rule: var
# status: current
def f(x: float, i: int, c: bool) -> float:
    return x
print(f(1.5, 2, True))
