# entry: f
# expect: accept
# judgement: synth, rule: binop
# status: current
def f(x: float, y: float) -> float:
    return x // y
print(f(-7.5, 2.0))
