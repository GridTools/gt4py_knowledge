# entry: f
# expect: accept
# judgement: synth, rule: tuple
# status: current
def f(x: float) -> tuple[float]:
    return (x,)
print(f(1.5))
