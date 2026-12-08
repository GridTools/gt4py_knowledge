# entry: f
# expect: accept
# judgement: synth, rule: binop
# status: current
def f(i: int, j: int) -> tuple[int, int]:
    return (i // j, i % j)
print(f(-7, 2))
print(f(7, -2))
print(f(-7, -2))
