# entry: f
# expect: accept
# judgement: synth, rule: var
# status: current
G: float = 9.81
def f(m: float) -> float:
    return m * G
print(f(2.0))
