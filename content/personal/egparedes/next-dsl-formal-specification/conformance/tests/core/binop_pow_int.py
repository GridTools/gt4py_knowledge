# entry: f
# expect: accept
# judgement: synth, rule: binop
# status: current
def f(i: int) -> int:
    return i ** 3 + i ** 0
print(f(-4))
