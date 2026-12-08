# entry: f
# expect: accept
# judgement: synth, rule: binop
# status: current
def f(i: int, j: int) -> int:
    return (i + j) * (i - j) + i // j + i % j
print(f(7, 2))
