# entry: f
# expect: accept
# judgement: synth, rule: call
# status: current
def g() -> float:
    return 1.5
def f(x: float) -> float:
    return x + g()
print(f(1.0))
