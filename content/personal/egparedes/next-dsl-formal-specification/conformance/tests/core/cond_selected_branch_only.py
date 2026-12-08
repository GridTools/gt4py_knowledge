# entry: f
# expect: accept
# judgement: synth, rule: cond
# status: current
def f(x: float, y: float) -> float:
    return x / y if y != 0.0 else 0.0
print(f(3.0, 0.0))
print(f(3.0, 2.0))
