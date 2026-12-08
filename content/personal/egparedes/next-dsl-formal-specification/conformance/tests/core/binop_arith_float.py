# entry: f
# expect: accept
# judgement: synth, rule: binop
# status: current
def f(x: float, y: float) -> float:
    return (x + y) * (x - y) / y + x // y
print(f(7.5, 2.0))
