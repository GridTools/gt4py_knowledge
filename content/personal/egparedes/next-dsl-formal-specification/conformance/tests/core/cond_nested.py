# entry: f
# expect: accept
# judgement: synth, rule: cond
# status: current
def f(x: float) -> float:
    return -1.0 if x < 0.0 else (1.0 if x > 0.0 else 0.0)
print(f(-2.5))
print(f(2.5))
print(f(0.0))
