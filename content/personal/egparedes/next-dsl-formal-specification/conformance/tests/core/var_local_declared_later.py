# entry: f
# expect: reject-type
# judgement: synth, rule: var
# status: current
G: float = 1.0
def f(x: float) -> float:
    y: float = x * G
    G: float = y
    return G
