# entry: f
# expect: reject-type
# judgement: synth, rule: var
# status: current
def f(x: float) -> float:
    return x * G
G: float = 2.0
print(f(1.0))
