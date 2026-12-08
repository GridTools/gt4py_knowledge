# entry: f
# expect: reject-type
# judgement: synth, rule: unop
# status: current
def f(c: bool) -> bool:
    return -c
