# entry: f
# expect: accept
# judgement: synth, rule: unop
# status: current
def f(c: bool) -> bool:
    return not c
print(f(True))
print(f(False))
