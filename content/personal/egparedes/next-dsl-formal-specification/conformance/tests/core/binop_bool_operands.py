# entry: f
# expect: reject-type
# judgement: synth, rule: binop
# status: current
def f(a: bool, b: bool) -> bool:
    return a + b
