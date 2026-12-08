# entry: f
# expect: accept
# judgement: synth, rule: var
# status: proposed
# needs: E3: a captured module-level int is typed int32 at the baseline
N: int = 3
def f(i: int) -> int:
    return i * N
print(f(2))
