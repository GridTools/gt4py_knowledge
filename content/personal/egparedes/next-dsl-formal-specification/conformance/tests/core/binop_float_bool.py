# entry: f
# expect: reject-type
# judgement: synth, rule: binop
# status: current
def f(x: float, b: bool) -> float:
    return x * b
