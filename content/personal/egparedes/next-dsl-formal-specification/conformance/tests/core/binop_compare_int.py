# entry: f
# expect: accept
# judgement: synth, rule: binop
# status: current
def f(i: int, j: int) -> tuple[bool, bool, bool, bool, bool, bool]:
    return (i < j, i <= j, i > j, i >= j, i == j, i != j)
print(f(1, 2))
print(f(2, 2))
