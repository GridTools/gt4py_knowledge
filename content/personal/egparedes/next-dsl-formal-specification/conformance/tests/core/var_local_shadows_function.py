# entry: f
# expect: accept
# judgement: synth, rule: var
# status: current
def g(x: float) -> float:
    return x
def f(x: float) -> float:
    g: float = x + x
    return g
print(f(1.5))
