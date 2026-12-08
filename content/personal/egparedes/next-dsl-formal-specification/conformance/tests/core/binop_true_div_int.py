# entry: f
# expect: accept
# judgement: synth, rule: binop
# status: proposed
# needs: decision: integer `/` returns float64
def f(i: int, j: int) -> float:
    return i / j
print(f(-7, 2))
print(f(6, 3))
