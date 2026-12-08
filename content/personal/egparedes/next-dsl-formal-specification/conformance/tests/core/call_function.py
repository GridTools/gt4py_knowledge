# entry: f
# expect: accept
# judgement: synth, rule: call
# status: current
def g(x: float, i: int) -> float:
    return x * x
def f(x: float, i: int) -> float:
    return g(g(x, i), i) + g(x, i)
print(f(1.5, 2))
