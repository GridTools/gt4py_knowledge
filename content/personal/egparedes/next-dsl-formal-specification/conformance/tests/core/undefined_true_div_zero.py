# entry: f
# expect: undefined
# judgement: synth, rule: binop
# status: current
def f(x: float, y: float) -> float:
    return x / y
print(f(1.0, 0.0))
