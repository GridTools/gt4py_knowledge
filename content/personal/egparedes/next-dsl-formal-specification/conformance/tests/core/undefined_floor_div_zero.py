# entry: f
# expect: undefined
# judgement: synth, rule: binop
# status: current
def f(i: int, j: int) -> int:
    return i // j
print(f(1, 0))
