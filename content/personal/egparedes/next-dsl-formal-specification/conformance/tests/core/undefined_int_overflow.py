# entry: f
# expect: undefined
# judgement: synth, rule: binop
# status: current
def f(i: int) -> int:
    return i * i
print(f(4611686018427387904))
